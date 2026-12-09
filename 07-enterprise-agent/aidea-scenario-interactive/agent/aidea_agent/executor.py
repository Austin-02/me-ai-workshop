"""A2A AgentExecutor: upgraded AIDEA scenario agent with conversational Q&A at every step,
mandatory Top-3 scenario selection gate, remembered single-scenario consultation, versioned 13-section
implementation plans (Markdown default, HTML on request), and confirmed-plan-bound editable PPT delivery."""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time

from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.tasks import TaskUpdater
from a2a.types import DataPart, Part, Task, TaskState, UnsupportedOperationError
from a2a.utils import new_agent_parts_message, new_agent_text_message, new_task
from a2a.utils.errors import ServerError
from a2ui.a2a import try_activate_a2ui_extension

from . import consult, content, delivery, diagnosis, flow, guards, llm, plan, ppt_client, scoring, state, ui
from .options import GOAL_FROM_PAIN, PAINS

log = logging.getLogger(__name__)

# B5: only a whole-message command counts (not a keyword inside a longer custom answer)
FAST = re.compile(r"^\s*(?:快点|直接出结果|直接给结果|跳过|跳过[，,]?\s*直接出结果)[。.!！\s]*$")
RESTART = re.compile(r"^\s*(?:重新开始|换一个官网再试|换个官网|重来)[。.!！\s]*$")
# One-step back from r1 -> start (URL form). Distinct from restart (full reset) and back_to_r1 (r2 -> r1).
BACK_TO_PREV = re.compile(r"^\s*(?:返回上一步|回到上一步|返回上一页)[。.!！\s]*$")

# Stage-bound button events; clicking an earlier/mismatched card button is idempotently rejected
EVENT_STAGE = {
    "submit_url": ("start", "closed_no_url"),
    "submit_r1": ("r1",),
    "back_to_start": ("r1",),
    "back_to_r1": ("r2",),
    "submit_r2": ("r2",),
    "skip_to_result": ("r2",),
    "select_scenario": ("result", "select"),
    "compare_top3": ("result", "select"),
    "confirm_select": ("select",),
    "cancel_select": ("select",),
    "open_switch": ("consult", "plan", "done"),
    "generate_plan": ("consult", "plan", "done"),
    "confirm_plan": ("plan",),
    "download_md": ("plan", "done"),
    "download_html": ("plan", "done"),
    "generate_ppt": ("plan", "done"),
}

STALE = "这一步已经提交过了，或该按钮已不再适用当前阶段。如需重来请点「重新开始」；也可以按下方当前卡片继续。"
SESSION_EXPIRED_MSG = "当前会话已过期或服务已重启，之前的诊断与咨询状态未能保留，不会在空白状态下继续生成内容。请重新输入官网网址开始。"
NO_URL_FINAL = "收到网址后我们再开始"
TEXT_ONLY = ("这个智能体需要 Gemini Enterprise 的交互界面（A2UI）来显示选项按钮。"
             "当前客户端没有启用 A2UI，请在 Gemini Enterprise 中使用本智能体。")

# In-process PPTX cache keyed by (context_id, content digest). plan_id alone is reused after restart.
_PPT_MEM_CACHE: dict[tuple[str, str], bytes] = {}


def _drop_ppt_cache(context_id: str) -> None:
    for key in [k for k in _PPT_MEM_CACHE if k[0] == context_id]:
        _PPT_MEM_CACHE.pop(key, None)


def _ppt_cache_key(context_id: str, plan_rec: dict, deck: dict) -> tuple[str, str]:
    payload = {
        "plan_id": plan_rec.get("plan_id"),
        "brand": plan_rec.get("brand"),
        "site_host": plan_rec.get("site_host"),
        "deck": deck,
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return context_id, hashlib.sha256(raw.encode("utf-8")).hexdigest()


WELCOME_MSG = (
    "你好！我是飞书深诺 Meet Social 的 AIDEA 营销场景顾问。"
    "我会先基于品牌公开官网做快速观察，再结合你的品类、渠道、痛点与数据技术条件，筛选优先 AI 营销场景，并围绕选定场景开展咨询与详细落地规划。\n\n"
    "全程支持 **点选卡片 + 自由对话** 混合交互：每一步都可以直接点选按钮，也可以随时在对话框补充背景、提问选项含义/推荐依据、暂停讨论或修改前面的回答。"
)


def _strip_url_from_text(text: str) -> str:
    """Remove only the extracted URL substring from free text, preserving all surrounding context."""
    for m in guards.URL_RE.finditer(text or ""):
        if guards.normalize_url(m.group(0)):
            return (text[:m.start()] + " " + text[m.end():]).strip()
    return (text or "").strip()


def _action(context: RequestContext) -> dict | None:
    for p in (context.message.parts if context.message else []):
        if isinstance(p.root, DataPart) and isinstance(p.root.data, dict):
            d = p.root.data
            ev = d.get("action") if d.get("version") in ("v0.9", "0.9") else None
            if ev is None and "userAction" in d:  # v0.8 shape, tolerated
                ev = d["userAction"]
            if isinstance(ev, dict) and ev.get("name"):
                return ev
    return None


class AideaExecutor(AgentExecutor):
    def __init__(self, agent_card):
        self.card = agent_card

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        task = context.current_task or new_task(context.message)
        if not context.current_task:
            await event_queue.enqueue_event(task)
        up = TaskUpdater(event_queue, task.id, task.context_id)
        ui_on = try_activate_a2ui_extension(context, self.card)
        st, session_status = state.get_with_meta(task.context_id)
        if session_status != "found":
            _drop_ppt_cache(task.context_id)
        ev = _action(context)
        text = context.get_user_input() or ""
        t0 = time.perf_counter()
        try:
            if not ui_on:
                parts = [ui.text_part(TEXT_ONLY)]
            else:
                parts = await self._step(st, ev, text, up, task, session_status=session_status)
        except (delivery.DeliveryError, ppt_client.PptRenderError, llm.GeminiAccessError) as err:
            log.warning("AIDEA_SAFE_ERR %s", json.dumps({"code": err.code, "stage": st.get("stage")}))
            parts = [ui.text_part(err.user_message)] + self._current_card(st)
        except Exception:  # never leak stack traces or internal details to the client
            log.exception("step failed")
            parts = [ui.text_part("抱歉，这一步处理失败了，请再试一次。")]
        st["timings"].setdefault("steps", []).append({
            "stage": st["stage"],
            "event": (ev or {}).get("name") or "text",
            "ms": int((time.perf_counter() - t0) * 1000),
        })
        state.put(task.context_id, st)
        await up.update_status(TaskState.completed, new_agent_parts_message(parts, task.context_id, task.id), final=True)

    async def _progress(self, up: TaskUpdater, task: Task, msg: str):
        await up.update_status(TaskState.working, new_agent_text_message(msg, task.context_id, task.id))

    def _return_to_start(self, st: dict, note: str = "") -> list[Part]:
        """Leave r1 back to the URL/start form without wiping session background.

        Preserves basics_draft / consult_memory / notes. Keeps site_url only as a form
        prefill so the user can edit and resubmit. Does NOT clear like restart.
        """
        prev_url = str(st.get("site_url") or "")
        basics = str(st.get("basics_draft") or "")
        st["stage"] = "start"
        st["asked_url"] = True
        msg = note or "已返回上一步。你可以修改或更换官网网址后重新开始诊断；之前补充的背景仍会保留。"
        return ui.to_parts(msg, ui.start_form(note="", url=prev_url, basics=basics))

    # ---------------- state machine ----------------
    async def _step(
        self,
        st: dict,
        ev: dict | None,
        text: str,
        up: TaskUpdater,
        task: Task,
        session_status: str = "found",
    ) -> list[Part]:
        state.ensure_fields(st)
        name = (ev or {}).get("name")
        ctx = (ev or {}).get("context") or {}

        # 1. Explicit restart always resets cleanly, including this context's PPT bytes.
        if name == "restart" or (not name and RESTART.search(text)):
            _drop_ppt_cache(task.context_id)
            st.clear()
            st.update(state.new_state())
            return ui.to_parts("好的，我们重新开始。", ui.start_form())

        # 2. Restart / TTL expiry guard: never silently continue mid-flow requests on an empty state
        has_fresh_url = bool(guards.extract_url(str(ctx.get("url") or "") if name == "submit_url" else text))
        if session_status == "expired" and not (name == "submit_url" or has_fresh_url):
            log.info("AIDEA_SESSION_EXPIRED %s", json.dumps({"event": name or "text"}))
            return ui.to_parts(SESSION_EXPIRED_MSG, ui.start_form("会话已过期，请重新输入官网网址开始。"))
        if session_status == "missing" and not has_fresh_url:
            if (name and name != "submit_url") or (not name and consult.is_orphan_midflow_request(text)):
                log.info("AIDEA_SESSION_LOST %s", json.dumps({"event": name or "text"}))
                return ui.to_parts(SESSION_EXPIRED_MSG, ui.start_form("会话未保留，请重新填写官网网址开始。"))

        # 3. Stale button guard across all stages
        if name and name in EVENT_STAGE and st["stage"] not in EVENT_STAGE[name]:
            log.info("AIDEA_STALE %s", json.dumps({"event": name, "stage": st["stage"]}))
            return [ui.text_part(STALE)] + self._current_card(st)

        # 4. Stage: start / closed_no_url
        if name == "submit_url" or (st["stage"] == "start" and not name):
            raw = str(ctx.get("url") or "") if name else text
            url = guards.extract_url(raw)
            if not url:
                clean_q, hit_q = guards.strip_sensitive(text)
                notice_q = (guards.SENSITIVE_NOTICE + "\n\n") if hit_q else ""
                if hit_q:
                    st["notes"].append(guards.SENSITIVE_NOTICE)
                if not name and consult.is_explicit_no_url(clean_q):
                    st["stage"] = "closed_no_url"
                    return [ui.text_part(notice_q + NO_URL_FINAL)]
                if not name and consult.is_question(clean_q):
                    ans_txt = await consult.answer_step_question("start", clean_q, st)
                    return ui.to_parts(notice_q + ans_txt, ui.start_form("准备好后，请在下方填写官网网址开始诊断。"))
                if not name:
                    if consult.is_pause_or_ack(clean_q) or re.match(r"^\s*(?:你好|您好|hi|hello|哈喽|早上好|下午好|在吗)[。.!！\s]*$", clean_q, re.I):
                        first_turn = not st["asked_url"]
                        st["asked_url"] = True
                        msg = WELCOME_MSG if first_turn else "好的，等你准备好随时在下方填写或发送品牌官网网址即可开始诊断。"
                        return ui.to_parts(notice_q + msg, ui.start_form())
                    # Substantive background info provided before URL: preserve in basics_draft and stay in start
                    prev_bd = (st.get("basics_draft") or "").strip()
                    st["basics_draft"] = f"{prev_bd}\n{clean_q}".strip()[:1000] if prev_bd else clean_q.strip()[:1000]
                    mem_added = consult.capture_early_memory(st, clean_q)
                    first_turn = not st["asked_url"]
                    st["asked_url"] = True
                    ack = "；".join(mem_added) if mem_added else "已先记下你的背景补充"
                    prefix = (WELCOME_MSG + "\n\n") if first_turn else ""
                    return ui.to_parts(
                        f"{notice_q}{prefix}{ack}。请再在下方填写或发送品牌公开官网网址，我就结合这些信息为你做快速诊断。",
                        ui.start_form(),
                    )
                note = "这次体验需要先有官网网址，才能做网站诊断。请填一下你们的官网网址。"
                st["asked_url"] = True
                return ui.to_parts("", ui.start_form(note))
            raw_basics = str(ctx.get("basics") or "") if name else _strip_url_from_text(text)
            prev_bd = (st.get("basics_draft") or "").strip()
            combined_basics = f"{prev_bd}\n{raw_basics}".strip() if (prev_bd and raw_basics.strip()) else (raw_basics.strip() or prev_bd)
            basics, hit = guards.strip_sensitive(combined_basics)
            if hit:
                st["notes"].append(guards.SENSITIVE_NOTICE)
            consult.capture_early_memory(st, basics)
            return await self._diagnose(st, url, basics.strip(), up, task)

        if st["stage"] == "closed_no_url":
            url = guards.extract_url(str(ctx.get("url") or "") or text)
            if url:
                raw_basics = str(ctx.get("basics") or "") if name else _strip_url_from_text(text)
                prev_bd = (st.get("basics_draft") or "").strip()
                combined_basics = f"{prev_bd}\n{raw_basics}".strip() if (prev_bd and raw_basics.strip()) else (raw_basics.strip() or prev_bd)
                basics, hit = guards.strip_sensitive(combined_basics)
                if hit:
                    st["notes"].append(guards.SENSITIVE_NOTICE)
                consult.capture_early_memory(st, basics)
                return await self._diagnose(st, url, basics.strip(), up, task)
            if consult.is_question(text):
                ans_txt = await consult.answer_step_question("start", text, st)
                return [ui.text_part(ans_txt + "\n\n" + NO_URL_FINAL)]
            return [ui.text_part(NO_URL_FINAL)]

        # 5. Stage: r1 (buttons accelerate; free-text questions & discussions stay in r1!)
        if st["stage"] == "r1":
            if name == "back_to_start" or (not name and BACK_TO_PREV.search(text)):
                return self._return_to_start(st)

            if name == "submit_r1":
                other_clean, _ = guards.strip_sensitive(str(ctx.get("other1") or ""))
                consult.capture_early_memory(st, other_clean)
                err = await flow.apply_r1(st, ctx)
                if err:
                    return [ui.text_part(err)] + ui.to_parts("", ui.r1_form(st["diagnosis"], st["prefill"], draft=st["r1_draft"]))
                st["stage"] = "r2"
                return ui.to_parts("", ui.r2_form(st["answers"]["pain1"], st["goal_guess"], st["prefill"]["assets"], st["answers"].get("pain2"), draft=st["r2_draft"]))

            clean_t, hit = guards.strip_sensitive(text)
            notice_prefix = (guards.SENSITIVE_NOTICE + "\n\n") if hit else ""
            if hit:
                st["notes"].append(guards.SENSITIVE_NOTICE)

            # Question / pause MUST be checked before any draft mutation or pain classification
            if consult.is_question(clean_t):
                ans_txt = await consult.answer_step_question("r1", clean_t, st)
                return [ui.text_part(notice_prefix + ans_txt)] + ui.to_parts("", ui.r1_form(st["diagnosis"], st["prefill"], draft=st["r1_draft"]))

            if consult.is_pause_or_ack(clean_t):
                msg = f"{notice_prefix}好的，先停在这里。等你确认好后，随时在下方点选或继续告诉我即可。"
                return [ui.text_part(msg)] + ui.to_parts("", ui.r1_form(st["diagnosis"], st["prefill"], draft=st["r1_draft"]))

            new_url = guards.extract_url(clean_t)
            if new_url:
                extra_b = _strip_url_from_text(clean_t)
                prev_bd = (st.get("basics_draft") or "").strip()
                comb = f"{prev_bd}\n{extra_b}".strip() if (prev_bd and extra_b) else (extra_b or prev_bd)
                consult.capture_early_memory(st, comb)
                return await self._diagnose(st, new_url, comb, up, task)

            mem_updates = consult.capture_early_memory(st, clean_t)
            draft_updates = consult.extract_r1_draft_updates(st, clean_t)

            if consult.is_advance_command(clean_t) or FAST.search(clean_t):
                draft_p1 = st["r1_draft"].get("pain1")
                if not draft_p1:
                    return [ui.text_part(notice_prefix + "在进入下一步前，请先点选或用文字告诉我你的「最大痛点」。")] + ui.to_parts(
                        "", ui.r1_form(st["diagnosis"], st["prefill"], draft=st["r1_draft"])
                    )
                r1_ctx = {
                    "category": [st["r1_draft"]["category"]] if st["r1_draft"].get("category") else ([st["prefill"]["category"]] if st["prefill"].get("category") else []),
                    "channels": st["r1_draft"].get("channels") or st["prefill"]["channels"],
                    "pain1": [draft_p1],
                    "pain2": [st["r1_draft"]["pain2"]] if st["r1_draft"].get("pain2") else [],
                    "other1": st["r1_draft"].get("other1") or "",
                }
                err = await flow.apply_r1(st, r1_ctx)
                if err:
                    return [ui.text_part(notice_prefix + err)] + ui.to_parts("", ui.r1_form(st["diagnosis"], st["prefill"], draft=st["r1_draft"]))
                if FAST.search(clean_t):
                    flow.apply_r2(st, st["r2_draft"] or None)
                    return await self._result(st, up, task)
                st["stage"] = "r2"
                return ui.to_parts("", ui.r2_form(st["answers"]["pain1"], st["goal_guess"], st["prefill"]["assets"], st["answers"].get("pain2"), draft=st["r2_draft"]))

            # Declarative free text in r1: classify (or keyword-match) a pain answer → preselect & ask confirm;
            # non-pain notes stay as supplements. Questions/pauses already returned above.
            raw_for_pain = clean_t.strip()
            # If strip wiped a qualitative phrase entirely, fall back to original non-sensitive-looking text
            if not raw_for_pain and text.strip() and hit:
                # keep notice; do not invent pain from redacted numeric secrets
                pass
            cls = await flow.classify_custom(raw_for_pain) if raw_for_pain else {"pain1": None}
            p_code = cls.get("pain1") if cls.get("pain1") in PAINS else None
            if not p_code and raw_for_pain:
                p_code = consult._match_pain_code(raw_for_pain)
                if p_code not in PAINS:
                    p_code = None
            p_code = consult.normalize_custom_pain_code(raw_for_pain, p_code)
            if p_code in PAINS:
                st["r1_draft"]["pain1"] = p_code
                st["r1_draft"]["other1"] = raw_for_pain[:160]
                msg = (
                    f"{notice_prefix}按你的描述，我理解你的最大痛点接近「**{PAINS[p_code]}**」，已为你预选在下方表单中。"
                    + (f"（同时已记录：{'；'.join(draft_updates + mem_updates)}）" if (draft_updates or mem_updates) else "")
                    + "\n\n请确认是否准确：如无误可点击「下一步」或直接回复「确认」继续；如需修改可直接改选。"
                )
                return [ui.text_part(msg)] + ui.to_parts("", ui.r1_form(st["diagnosis"], st["prefill"], draft=st["r1_draft"]))

            if not raw_for_pain and hit:
                msg = (
                    f"{notice_prefix}刚才的内容被识别为具体经营数据/敏感信息并已忽略。"
                    "请用方向性语言描述你的最大痛点（例如「利润率不高」「转化率低」），"
                    "或直接点选下方选项；也可以在对话框继续回答。"
                )
                return [ui.text_part(msg)] + ui.to_parts("", ui.r1_form(st["diagnosis"], st["prefill"], draft=st["r1_draft"]))

            ack = "；".join(draft_updates + mem_updates) if (draft_updates or mem_updates) else "已收到你的补充"
            msg = (
                f"{notice_prefix}{ack}。我们还在第 1 步确认品类/渠道/痛点："
                "你可以直接用文字回答最大痛点，或在卡片上点选；信息够了我再带你进入下一步。"
            )
            return [ui.text_part(msg)] + ui.to_parts("", ui.r1_form(st["diagnosis"], st["prefill"], draft=st["r1_draft"]))

        # 6. Stage: r2 (buttons or explicit skip/advance move to Top 3; questions & notes stay in r2!)
        if st["stage"] == "r2":
            if name == "back_to_r1":
                for k in ("subpain", "goal", "data", "team", "tech", "stage"):
                    v = flow._one(ctx.get(k))
                    if v:
                        st["r2_draft"][k] = v
                if "assets" in ctx:
                    st["r2_draft"]["assets"] = flow._many(ctx.get("assets"))
                if ctx.get("other2") is not None:
                    st["r2_draft"]["other2"] = str(ctx.get("other2") or "")[:160]
                st["stage"] = "r1"
                return [ui.text_part("已返回第 1 步，你可以修改品类、渠道或痛点后重新点击「下一步」。")] + ui.to_parts(
                    "", ui.r1_form(st["diagnosis"], st["prefill"], draft=st["r1_draft"])
                )

            if name in ("submit_r2", "skip_to_result"):
                other_clean, _ = guards.strip_sensitive(str(ctx.get("other2") or ""))
                consult.capture_early_memory(st, other_clean)
                flow.apply_r2(st, ctx)
                return await self._result(st, up, task)
            if FAST.search(text) or consult.is_advance_command(text):
                flow.apply_r2(st, st["r2_draft"] or None)
                return await self._result(st, up, task)

            clean_t, hit = guards.strip_sensitive(text)
            notice_prefix = (guards.SENSITIVE_NOTICE + "\n\n") if hit else ""
            if hit:
                st["notes"].append(guards.SENSITIVE_NOTICE)

            # Question / pause MUST be checked before any draft mutation
            if consult.is_question(clean_t):
                ans_txt = await consult.answer_step_question("r2", clean_t, st)
                return [ui.text_part(notice_prefix + ans_txt)] + ui.to_parts(
                    "", ui.r2_form(st["answers"]["pain1"], st["goal_guess"], st["prefill"]["assets"], st["answers"].get("pain2"), draft=st["r2_draft"])
                )

            if consult.is_pause_or_ack(clean_t):
                msg = f"{notice_prefix}好的，先停在这里。等你确认好后，随时点选下方选项或点击「计算 Top 3」继续。"
                return [ui.text_part(msg)] + ui.to_parts(
                    "", ui.r2_form(st["answers"]["pain1"], st["goal_guess"], st["prefill"]["assets"], st["answers"].get("pain2"), draft=st["r2_draft"])
                )

            new_url = guards.extract_url(clean_t)
            if new_url:
                extra_b = _strip_url_from_text(clean_t)
                consult.capture_early_memory(st, extra_b)
                return await self._diagnose(st, new_url, extra_b, up, task)

            corr = consult.extract_explicit_answer_updates(clean_t, st)
            if corr["r1_updates"]:
                self._apply_answer_corrections(st, corr)
                desc = "；".join(corr["descriptions"])
                msg = f"{notice_prefix}已按你的更正更新第 1 步信息（{desc}），并同步刷新下方第 2 步表单。你可以继续调整或点击「计算 Top 3」。"
                return [ui.text_part(msg)] + ui.to_parts(
                    "", ui.r2_form(st["answers"]["pain1"], st["goal_guess"], st["prefill"]["assets"], st["answers"].get("pain2"), draft=st["r2_draft"])
                )

            mem_updates = consult.capture_early_memory(st, clean_t)
            draft_updates = consult.extract_r2_draft_updates(st, clean_t)

            st["r2_draft"]["other2"] = clean_t.strip()[:160]
            ack = "；".join(draft_updates + mem_updates) if (draft_updates or mem_updates) else "已记下你的补充信息"
            msg = f"{notice_prefix}{ack}（尚未提交）。我们还在第 2 步，你可继续补充或提问；准备好了说「继续」或让我计算 Top 3 即可。"
            return [ui.text_part(msg)] + ui.to_parts(
                "", ui.r2_form(st["answers"]["pain1"], st["goal_guess"], st["prefill"]["assets"], st["answers"].get("pain2"), draft=st["r2_draft"])
            )

        # 7. Stage: result / select (Mandatory Top-3 Scenario Selection Gate)
        if st["stage"] in ("result", "select"):
            return await self._handle_selection_stage(st, name, ctx, text, up, task)

        # 8. Stage: consult / plan / done
        if st["stage"] in ("consult", "plan", "done"):
            return await self._handle_post_selection_stage(st, name, ctx, text, up, task)

        return [ui.text_part("请按界面提示继续。")]

    # ---------------- selection gate ----------------
    async def _handle_selection_stage(
        self,
        st: dict,
        name: str | None,
        ctx: dict,
        text: str,
        up: TaskUpdater | None = None,
        task: Task | None = None,
    ) -> list[Part]:
        slots = st.get("slots") or []
        if not slots:
            st["stage"] = "start"
            return ui.to_parts(SESSION_EXPIRED_MSG, ui.start_form())

        if name == "compare_top3":
            cmp_txt = consult.compare_scenarios(slots, [0, 1, 2], st["answers"], st["diagnosis"], st=st)
            return [ui.text_part(cmp_txt)] + self._current_card(st)

        if name == "cancel_select":
            st["pending_selection"] = None
            st["stage"] = "result"
            return [ui.text_part("已返回候选列表，请重新选择你要深入的场景。")] + ui.to_parts("", ui.result_card(st["top_lines"]))

        if name == "select_scenario":
            try:
                idx = int(ctx.get("slot", 0))
            except (TypeError, ValueError):
                idx = 0
            idx = max(0, min(len(slots) - 1, idx))
            sl = slots[idx]
            if sl["level"] == "L1" and sl.get("options"):
                st["pending_selection"] = {"slot_index": idx, "l2_id": None}
                st["stage"] = "select"
                cand_title = content._slot_name(sl, st["answers"])
                return [
                    ui.text_part(f"你选择了方向级场景「**{cand_title}**」。请在下方选择一个具体子做法（或保持按整体方向咨询），点击「确认选定」继续：")
                ] + ui.to_parts("", ui.select_confirm_card(cand_title, idx, sl["options"]))
            return self._confirm_and_enter_consult(st, idx, None)

        if name == "confirm_select":
            pend = st.get("pending_selection") or {}
            try:
                idx = int(ctx.get("slot", pend.get("slot_index", 0)))
            except (TypeError, ValueError):
                idx = 0
            idx = max(0, min(len(slots) - 1, idx))
            raw_l2 = flow._one(ctx.get("l2_id")) or pend.get("l2_id")
            l2_id = None if raw_l2 in (None, "", "L1_KEEP") else str(raw_l2)
            return self._confirm_and_enter_consult(st, idx, l2_id)

        # Free-text handling in result / select
        clean_t, hit = guards.strip_sensitive(text)
        prefix = (guards.SENSITIVE_NOTICE + "\n\n") if hit else ""
        mem_updates = consult.capture_early_memory(st, clean_t)

        # Gate: block premature detailed plan or PPT before a scenario is explicitly selected and confirmed
        if plan.is_ppt_request(clean_t) or plan.parse_plan_request(clean_t) is not None:
            gate_msg = (
                f"{prefix}在生成详细落地规划或可编辑 PPT 之前，需要先选定并确认一个要深入的场景。"
                "你可以直接说想先深入哪一个，或先对比/询问候选差异。"
            )
            return [ui.text_part(gate_msg)] + self._current_card(st)

        # Selection ops (point-and-click style intents) stay deterministic.
        parsed = consult.parse_selection_turn(clean_t, slots, has_pending=(st["stage"] == "select" and bool(st.get("pending_selection"))))
        intent = parsed["intent"]

        if intent == "confirm" and st["stage"] == "select" and st.get("pending_selection"):
            pend = st["pending_selection"]
            return self._confirm_and_enter_consult(st, pend["slot_index"], pend.get("l2_id"), prefix=prefix)

        if intent == "compare":
            pend = st.get("pending_selection") or {}
            if st["stage"] == "select" and not parsed.get("explicit_indices") and 0 <= pend.get("slot_index", -1) < len(slots):
                sl_pend = slots[pend["slot_index"]]
                if sl_pend.get("level") == "L1" and sl_pend.get("options"):
                    cmp_txt = consult.compare_l2_options(sl_pend, st["answers"])
                    return [ui.text_part(prefix + cmp_txt)] + self._current_card(st)
            cmp_txt = consult.compare_scenarios(slots, parsed["indices"], st["answers"], st["diagnosis"], st=st)
            return [ui.text_part(prefix + cmp_txt)] + self._current_card(st)

        if intent == "explain":
            # Never silently set pending_selection on explain in result stage (prevents bare '好/可以' from locking!)
            exp_txt = await consult.explain_top3_async(slots, parsed["indices"], st["answers"], st["diagnosis"], st.get("pain2_rule", "n/a"), st=st)
            return [ui.text_part(prefix + exp_txt)] + self._current_card(st)

        if intent == "choose":
            return self._confirm_and_enter_consult(st, parsed["slot_index"], parsed.get("l2_id"), prefix=prefix)

        if intent == "ambiguous":
            idx = parsed["slot_index"]
            sl = slots[idx]
            l2_id = parsed.get("l2_id")
            st["pending_selection"] = {"slot_index": idx, "l2_id": l2_id}
            st["stage"] = "select"
            cand_title = scoring.SCN[l2_id]["name"] if (l2_id and l2_id in scoring.SCN) else content._slot_name(sl, st["answers"])
            ask = f"{prefix}为避免误锁场景，请确认你是否要选定「**{cand_title}**」作为本次深入场景？（可点「确认选定」或直接回复「确认」）"
            return [ui.text_part(ask)] + ui.to_parts(
                "", ui.select_confirm_card(cand_title, idx, sl.get("options") if (sl["level"] == "L1" and not l2_id) else None, l2_id)
            )

        if consult.is_pause_or_ack(clean_t):
            pause_msg = f"{prefix}好的，先停在 Top 3 选定这一步。你和团队对齐后，随时继续补充条件或告诉我更想先深入的方向。"
            return [ui.text_part(pause_msg)] + self._current_card(st)

        # Dialogue layer for remaining free text (questions, corrections, rediagnosis, chat).
        # Rules only classify; LLM understands then we act (update / recompute / reply).
        dialogue = await consult.interpret_selection_dialogue(clean_t, st)
        if dialogue.get("affects_top3") and (dialogue.get("r1_updates") or dialogue.get("r2_updates") or dialogue.get("recompute_top3")):
            self._apply_answer_corrections(st, dialogue)
            desc = "；".join(dialogue.get("descriptions") or [])
            lead = (dialogue.get("reply") or "").strip()
            if desc and "重新计算" not in lead:
                corr_prefix = f"{prefix}{lead}\n\n已更新评估条件（{desc}），并为你重新计算 Top 3 优先场景：\n\n" if lead else f"{prefix}已更新评估条件（{desc}），并为你重新计算 Top 3 优先场景：\n\n"
            else:
                corr_prefix = f"{prefix}{lead}\n\n" if lead else prefix
            return await self._result(st, up, task, prefix=corr_prefix)

        reply = (dialogue.get("reply") or consult.natural_selection_free_reply(clean_t, st, mem_updates=mem_updates or None))
        if mem_updates and "已记下" not in reply:
            reply = "已记下：" + "；".join(mem_updates) + "。" + reply
        return [ui.text_part(prefix + reply)] + self._current_card(st)

    def _confirm_and_enter_consult(self, st: dict, slot_idx: int, l2_id: str | None, prefix: str = "") -> list[Part]:
        sel, switched = consult.lock_scenario(st, slot_idx, l2_id)
        log.info(
            "AIDEA_SELECT %s",
            json.dumps({
                "domain": guards.site_host(st.get("site_url", "")),
                "scenario_id": sel["id"],
                "level": sel["level"],
                "slot_index": slot_idx,
                "switched": switched,
            }, ensure_ascii=False),
        )
        welcome = prefix + consult.selection_welcome(st, switched=switched)
        return [ui.text_part(welcome)] + ui.to_parts("", ui.consult_card(sel["name"], len(st["consult_memory"]["constraints"])))

    # ---------------- consult / plan / ppt stages ----------------
    async def _handle_post_selection_stage(
        self,
        st: dict,
        name: str | None,
        ctx: dict,
        text: str,
        up: TaskUpdater,
        task: Task,
    ) -> list[Part]:
        # Support legacy test where st["stage"] == "done" with no selected_scenario
        if st["stage"] == "done" and not st.get("selected_scenario"):
            return [ui.text_part("本次方案已生成。")] + ui.to_parts("", ui.restart_card())

        clean_t, hit = guards.strip_sensitive(text)
        prefix = (guards.SENSITIVE_NOTICE + "\n\n") if hit else ""
        if hit:
            st["notes"].append(guards.SENSITIVE_NOTICE)

        # 1. Button-triggered stale plan_id check on plan-specific actions
        if name in ("confirm_plan", "download_md", "download_html", "generate_ppt"):
            btn_pid = str(ctx.get("plan_id") or "").strip()
            if btn_pid and btn_pid != (st.get("current_plan_id") or ""):
                log.info("AIDEA_STALE %s", json.dumps({"event": name, "stage": st["stage"], "reason": "stale_plan_id"}))
                return [ui.text_part("这是旧版或历史场景规划卡片上的按钮，当前状态已更新，请使用下方最新卡片操作。")] + self._current_card(st)

        # 2. Switch scenario (via button or text)
        if name == "open_switch":
            st["pending_selection"] = None
            st["stage"] = "result"
            return [ui.text_part("好的，请重新选择你要深入的场景（切换后原场景的规划不会冒充新场景的当前规划）：")] + ui.to_parts(
                "", ui.result_card(st["top_lines"])
            )

        if not name and consult.SWITCH_RE.search(clean_t) and st.get("slots"):
            m = consult.match_slots_from_text(clean_t, st["slots"])
            if len(m["indices"]) == 1:
                idx = m["indices"][0]
                sl = st["slots"][idx]
                sub_id = m["sub_l2"].get(idx)
                if sl["level"] == "L2" or sub_id:
                    return self._confirm_and_enter_consult(st, idx, sub_id, prefix=prefix)
                st["pending_selection"] = {"slot_index": idx, "l2_id": None}
                st["stage"] = "select"
                cand_title = content._slot_name(sl, st["answers"])
                return [ui.text_part(f"{prefix}你要切换到「**{cand_title}**」，请先在下方确认具体做法：")] + ui.to_parts(
                    "", ui.select_confirm_card(cand_title, idx, sl.get("options"))
                )
            st["pending_selection"] = None
            st["stage"] = "result"
            return [ui.text_part(f"{prefix}好的，请从 Top 3 中选择你要切换到的新场景：")] + ui.to_parts("", ui.result_card(st["top_lines"]))

        # 2b. Explicit upstream R1/R2 answer correction in consult / plan / done -> recompute Top 3 & invalidate stale confirmed plan
        if not name and clean_t:
            corr = consult.extract_explicit_answer_updates(clean_t, st)
            if corr["affects_top3"] and (corr["r1_updates"] or corr["r2_updates"]):
                self._apply_answer_corrections(st, corr)
                ans = st["answers"]
                sel_res = scoring.apply_pain2_rule(scoring.select(ans), ans)
                st["slots"] = sel_res["slots"]
                st["pain2_rule"] = sel_res.get("pain2_rule", "n/a")
                st["top_lines"] = [
                    f"{'①②③'[i]} {content._slot_name(sl, ans)}　{sl['quad']}｜{sl['readiness']}"
                    for i, sl in enumerate(st["slots"])
                ]
                had_plan = bool(st.get("current_plan_id") or any(p.get("confirmed") for p in st.get("plan_versions", [])))
                for p in st.get("plan_versions", []):
                    p["confirmed"] = False
                st["current_plan_id"] = None
                st["stage"] = "consult"
                desc = "；".join(corr["descriptions"])
                inval_note = (
                    "由于上游评估条件已变更，先前的详细落地规划版本已自动取消确认并失效，需在核对当前场景后重新生成并确认规划，不可直接基于旧规划导出 PPT。"
                    if had_plan
                    else "已同步刷新候选场景匹配信息。"
                )
                top_preview = "\n".join(st["top_lines"])
                msg = (
                    f"{prefix}已按你的更正更新评估条件（{desc}），并重新计算了 Top 3 排序：\n{top_preview}\n\n"
                    f"{inval_note}\n你可以继续围绕当前场景咨询并重新生成详细落地规划，或点击「切换场景」改选其他候选。"
                )
                return [ui.text_part(msg)] + self._current_card(st)

        # 3. Strict PPT trigger (ONLY button 'generate_ppt' or explicit PPT command; NEVER incidental '生成')
        if name == "generate_ppt" or (not name and plan.is_ppt_request(clean_t)):
            cur_plan, p_status = state.get_current_plan(st)
            if p_status == "scenario_mismatch" or p_status == "none" or not cur_plan:
                scn_name = st["selected_scenario"]["name"]
                msg = (
                    f"{prefix}当前选定场景「**{scn_name}**」还没有对应的详细落地规划。"
                    "为避免使用通用短模板冒充落地规划，请先回复「生成详细落地规划」（或点击下方按钮），审阅并确认规划版本后再生成 PPT。"
                )
                return [ui.text_part(msg)] + self._current_card(st)
            if p_status == "expired":
                st["stage"] = "consult"
                msg = f"{prefix}规划版本 `{cur_plan['version']}` 已超过有效期，请先回复「生成详细落地规划」刷新并确认最新版本后再生成 PPT。"
                return [ui.text_part(msg)] + self._current_card(st)
            if plan.is_degraded_plan(cur_plan):
                msg = (
                    f"{prefix}当前版本 `{cur_plan['version']}` 为 **失败/降级草稿**，不可用于生成 PPT。"
                    "请先回复「重新生成规划」或点击下方按钮重新生成完整详细落地规划，确认后再生成 PPT。"
                )
                return [ui.text_part(msg)] + self._current_card(st)
            if not cur_plan.get("confirmed"):
                msg = (
                    f"{prefix}当前详细落地规划（`{cur_plan['version']}`）尚未确认。"
                    f"请先核对 `{cur_plan['version']}` 内容：如确认无误，请点击下方「确认当前规划版本」或回复「确认 {cur_plan['version']}」，确认后即可按该版本生成可编辑 PPT。"
                )
                return [ui.text_part(msg)] + self._current_card(st)
            return await self._deliver_plan_ppt(st, cur_plan, up, task, prefix=prefix)

        # 4. Plan confirmation (button or explicit confirmation text)
        if name == "confirm_plan" or (not name and plan.is_plan_confirm(clean_t, in_plan_stage=(st["stage"] == "plan"))):
            cur_plan, p_status = plan.confirm_current_plan(st)
            if p_status == "expired":
                st["stage"] = "consult"
                return [ui.text_part(f"{prefix}该规划版本已超过有效期，请先重新生成最新落地规划后再确认。")] + self._current_card(st)
            if p_status == "degraded":
                ver_lbl = cur_plan["version"] if cur_plan else "当前版本"
                return [
                    ui.text_part(
                        f"{prefix}`{ver_lbl}` 为模型生成异常后的 **失败/降级草稿**，不可直接确认。"
                        "请先回复「重新生成规划」或点击「重新生成详细落地规划」重试生成正式规划后再确认。"
                    )
                ] + self._current_card(st)
            if p_status != "ok" or not cur_plan:
                return [ui.text_part(f"{prefix}当前尚未生成可确认的落地规划，请先回复「生成详细落地规划」。")] + self._current_card(st)
            log.info(
                "AIDEA_PLAN %s",
                json.dumps({
                    "event": "confirm",
                    "domain": guards.site_host(st.get("site_url", "")),
                    "scenario_id": cur_plan["scenario_id"],
                    "version": cur_plan["version"],
                }, ensure_ascii=False),
            )
            msg = (
                f"{prefix}已确认《**{cur_plan['scenario_name']}**》详细落地规划 **`{cur_plan['version']}`**。\n\n"
                f"现在如需基于 `{cur_plan['version']}` 生成可编辑 PPT，请点击下方「按已确认规划生成 PPT」或明确回复「生成 PPT」；"
                "如需继续调整范围或约束，也可直接输入修改意见生成新版本。"
            )
            return [ui.text_part(msg)] + ui.to_parts("", ui.plan_card(cur_plan["scenario_name"], cur_plan["plan_id"], cur_plan["version"], True))

        # 5. Export existing plan version as Markdown or HTML without bumping version
        cur_plan, p_status = state.get_current_plan(st)
        if name in ("download_md", "download_html") or (not name and p_status == "ok" and cur_plan and plan.is_html_export_only(clean_t)):
            if p_status == "expired":
                st["stage"] = "consult"
                return [ui.text_part(f"{prefix}该规划版本已过期，请先重新生成最新详细落地规划。")] + self._current_card(st)
            if p_status != "ok" or not cur_plan:
                return [ui.text_part(f"{prefix}当前暂无可导出的规划版本，请先生成详细落地规划。")] + self._current_card(st)
            export_fmt = "md" if name == "download_md" else "html"
            return await self._deliver_plan_files(st, cur_plan, export_fmt, include_overview=False, prefix=prefix)

        # 6. Create or revise versioned detailed implementation plan
        plan_req = {"format": str(ctx.get("format") or "md").lower()} if name == "generate_plan" else plan.parse_plan_request(clean_t, in_plan_stage=(st["stage"] in ("plan", "done")))
        if plan_req is not None:
            if clean_t and not name:
                consult.update_consult_memory(st, clean_t)
            await self._progress(up, task, "正在结合咨询记录编写 13 节详细落地规划…")
            t0 = time.perf_counter()
            new_plan = await plan.create_plan_version(st, user_request=clean_t)
            st["timings"]["plan_ms"] = int((time.perf_counter() - t0) * 1000)
            fmt = plan_req["format"] if plan_req["format"] in ("md", "html", "both") else "md"
            log.info(
                "AIDEA_PLAN %s",
                json.dumps({
                    "event": "create",
                    "domain": guards.site_host(st.get("site_url", "")),
                    "scenario_id": new_plan["scenario_id"],
                    "version": new_plan["version"],
                    "format": fmt,
                    "generation_status": new_plan.get("generation_status", "ok"),
                    "constraints_count": len(new_plan["constraints_snapshot"]),
                }, ensure_ascii=False),
            )
            return await self._deliver_plan_files(st, new_plan, fmt, include_overview=True, prefix=prefix)

        # 7. Conversational turn in consult / plan / done
        diff = consult.update_consult_memory(st, clean_t)
        has_mem_change = any(diff[k] for k in ("constraints", "facts", "assumptions", "scope_notes"))

        # In plan/done stage, a declarative constraint/scope modification produces a revised plan version (v2, v3...)
        if st["stage"] in ("plan", "done") and has_mem_change and not consult.is_question(clean_t) and not consult.is_assumptions_inspection(clean_t):
            await self._progress(up, task, "正在按你的最新修订生成新版本落地规划…")
            new_plan = await plan.create_plan_version(st, user_request=clean_t)
            log.info(
                "AIDEA_PLAN %s",
                json.dumps({
                    "event": "revise",
                    "domain": guards.site_host(st.get("site_url", "")),
                    "scenario_id": new_plan["scenario_id"],
                    "version": new_plan["version"],
                    "generation_status": new_plan.get("generation_status", "ok"),
                    "constraints_count": len(new_plan["constraints_snapshot"]),
                }, ensure_ascii=False),
            )
            return await self._deliver_plan_files(st, new_plan, "md", include_overview=True, prefix=prefix)

        reply = await consult.reply_consult(st, clean_t, diff)
        out_parts = [ui.text_part(prefix + reply)] + self._current_card(st)
        if st["stage"] == "done":
            out_parts += ui.to_parts("", ui.restart_card())
        return out_parts

    def _apply_answer_corrections(self, st: dict, corr: dict) -> None:
        ans = st.setdefault("answers", {})
        prov = st.setdefault("provenance", {})
        r1_d = st.setdefault("r1_draft", {})
        r2_d = st.setdefault("r2_draft", {})
        for k, v in corr.get("r1_updates", {}).items():
            ans[k] = v
            prov[k] = "客户提供"
            r1_d[k] = v
        if "pain2" in corr.get("r1_updates", {}):
            # explicit customer correction of the second pain → treat as chosen, free text won't override it later
            if ans.get("pain2"):
                ans["pain2_source"] = "chip"
            else:
                ans.pop("pain2_source", None)
        if "pain1" in corr.get("r1_updates", {}):
            new_p1 = ans["pain1"]
            st["goal_guess"] = GOAL_FROM_PAIN[new_p1]
            if r2_d.get("subpain") and not str(r2_d["subpain"]).startswith(new_p1):
                r2_d.pop("subpain", None)
            if ans.get("subpain") and not str(ans["subpain"]).startswith(new_p1):
                ans["subpain"] = "不确定"
                ans["subpain_label"] = None
            if "goal" not in corr.get("r2_updates", {}):
                ans["goal"] = st["goal_guess"]
        for k, v in corr.get("r2_updates", {}).items():
            ans[k] = v
            r2_d[k] = v
            if k in ("data", "stage", "goal"):
                prov[k] = "客户提供"
        if corr.get("descriptions"):
            st.setdefault("notes", []).append("客户更正：" + "；".join(corr["descriptions"]))

    # ---------------- core diagnosis, scoring, and file delivery ----------------
    async def _diagnose(self, st, url, basics, up, task) -> list[Part]:
        await self._progress(up, task, "正在基于公开信息做快速网站诊断…")
        t = time.perf_counter()
        d = await diagnosis.diagnose(url, basics)
        st["timings"]["diagnosis_ms"] = int((time.perf_counter() - t) * 1000)
        st["diagnosis"] = d.to_dict()
        st["prefill"] = diagnosis.prefill(d.signals)
        st["r1_draft"] = {
            "category": st["prefill"].get("category"),
            "channels": list(st["prefill"].get("channels") or ["A"]),
            "pain1": None,
            "pain2": None,
            "other1": "",
        }
        if basics:
            consult.extract_r1_draft_updates(st, basics)
            consult.extract_r2_draft_updates(st, basics)
            if not st["r1_draft"].get("pain1"):
                p1_kw = consult._match_pain_code(basics)
                if p1_kw and any(w in basics for w in ("痛点", "问题是", "卡点", "最头疼")):
                    st["r1_draft"]["pain1"] = p1_kw
        st["site_url"] = url
        st["stage"] = "r1"
        lead = ""
        if st["notes"] and st["notes"][-1] == guards.SENSITIVE_NOTICE:
            lead = guards.SENSITIVE_NOTICE
        if not st["diagnosis"].get("access_issue") and all(i["status"] == "未获取到" for i in st["diagnosis"]["items"]):
            lead = (lead + "\n" if lead else "") + "网站信息未获取到，可以在下面的输入框粘贴首页或商品页文字；我会照常继续，请补充品类和渠道。"
        return ui.to_parts(lead, ui.r1_form(st["diagnosis"], st["prefill"], draft=st["r1_draft"]))

    async def _result(self, st, up, task, prefix: str = "") -> list[Part]:
        if up and task:
            await self._progress(up, task, "正在按 AIDEA 规则计算 Top 3 候选场景…")
        ans = st["answers"]
        ans.setdefault("goal", GOAL_FROM_PAIN[ans["pain1"]])
        t = time.perf_counter()
        sel = scoring.apply_pain2_rule(scoring.select(ans), ans)  # explicit post-selection rule (kept intact)
        rec = scoring.scoring_record(ans)
        st["timings"]["scoring_ms"] = round((time.perf_counter() - t) * 1000, 2)
        slots = sel["slots"]
        ctx = {
            "answers": ans,
            "provenance": st["provenance"],
            "diagnosis": st["diagnosis"],
            "slots": slots,
            "library": {
                s["item"]["id"] if s["level"] == "L2" else s["lead"]["id"]: scoring.SCN[s["item"]["id"] if s["level"] == "L2" else s["lead"]["id"]]
                for s in slots
            },
        }
        t = time.perf_counter()
        text = content.template_text(ctx)
        st["timings"]["content_ms"] = int((time.perf_counter() - t) * 1000)
        st["content_fallbacks"] = []
        # Note: we intentionally do NOT call deck_writer / write_text or preassemble the legacy 10-page deck in _result.
        st["slots"] = slots
        st["pain2_rule"] = sel.get("pain2_rule", "n/a")
        st["selected_scenario"] = None
        st["pending_selection"] = None
        summary = content.chat_summary(ctx, text, rec, sel)
        free_analysis = consult.free_text_result_analysis(st, slots)
        if free_analysis:
            summary += "\n\n" + free_analysis
        if st["notes"]:
            summary += "\n\n说明：" + "；".join(dict.fromkeys(st["notes"]))
        summary += "\n\n**下一步**：请先从以上 Top 3 中选择并确认 **一个** 要深入的场景（可点下方按钮、输入序号/名称，或先输入「对比」比较差异）。"
        st["top_lines"] = [
            f"{'①②③'[i]} {content._slot_name(sl, ans)}　{sl['quad']}｜{sl['readiness']}"
            for i, sl in enumerate(slots)
        ]
        st["record"], st["stage"] = rec, "result"
        log.info("AIDEA_SCORE %s", json.dumps({"record": rec, "pain2_rule": sel.get("pain2_rule")}, ensure_ascii=False, default=str))
        log.info("AIDEA_ANSWERS %s", json.dumps(anon_answers(st, sel), ensure_ascii=False))
        return [ui.text_part(prefix + summary)] + ui.to_parts("", ui.result_card(st["top_lines"]))

    async def _emit_file_bundle(self, st: dict, data: bytes, filename: str, mime_type: str, kind_label: str) -> list[Part]:
        parts: list[Part] = []
        m = delivery.mode()
        if m in ("signed_url", "both"):
            minutes = delivery.signed_url_minutes()
            try:
                t = time.perf_counter()
                url = await delivery.signed_url(data, filename, minutes, mime_type=mime_type)
                st["timings"]["signed_url_ms"] = int((time.perf_counter() - t) * 1000)
                parts += ui.to_parts("", ui.download_card(url, minutes, kind=kind_label))
            except delivery.DeliveryError:
                if m == "signed_url":
                    raise
                log.warning("AIDEA_SIGNED_URL_FALLBACK_INLINE %s", json.dumps({"kind": kind_label}))
        if m in ("inline", "both"):
            parts.append(delivery.file_part(data, filename, mime_type=mime_type))
        delivery.save_local(data, filename)
        return parts

    async def _deliver_plan_files(
        self,
        st: dict,
        plan_rec: dict,
        fmt: str,
        include_overview: bool = True,
        prefix: str = "",
    ) -> list[Part]:
        brand_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", plan_rec["brand"]).strip("_") or "brand"
        base = f"{brand_slug}_{plan_rec['scenario_id']}_plan_{plan_rec['version']}"
        parts: list[Part] = []
        if include_overview:
            parts.append(ui.text_part(prefix + plan.plan_chat_overview(plan_rec, fmt=fmt)))
        else:
            label = "Markdown" if fmt == "md" else "HTML"
            deg_note = "（⚠️ 失败/降级草稿，不可直接确认）" if plan.is_degraded_plan(plan_rec) else ""
            parts.append(ui.text_part(f"{prefix}已导出《{plan_rec['scenario_name']}》详细落地规划（`{plan_rec['version']}`）{deg_note}的 {label} 文件。"))

        if fmt in ("md", "both"):
            md_bytes = plan_rec["markdown"].encode("utf-8")
            parts += await self._emit_file_bundle(st, md_bytes, f"{base}.md", delivery.MD_MIME, f"规划 Markdown ({plan_rec['version']})")
        if fmt in ("html", "both"):
            html_bytes = plan.render_html(plan_rec).encode("utf-8")
            parts += await self._emit_file_bundle(st, html_bytes, f"{base}.html", delivery.HTML_MIME, f"规划 HTML ({plan_rec['version']})")

        parts += ui.to_parts(
            "",
            ui.plan_card(
                plan_rec["scenario_name"],
                plan_rec["plan_id"],
                plan_rec["version"],
                bool(plan_rec.get("confirmed")),
                degraded=plan.is_degraded_plan(plan_rec),
            ),
        )
        return parts

    async def _deliver_plan_ppt(self, st: dict, plan_rec: dict, up: TaskUpdater, task: Task, prefix: str = "") -> list[Part]:
        # Hard safety invariants: only confirmed, non-degraded aidea-plan-v1 bound to this plan_id can ever be rendered
        if plan.is_degraded_plan(plan_rec):
            raise ppt_client.PptRenderError("失败/降级草稿不可用于生成 PPT，请先重新生成并确认详细落地规划。", code="degraded_plan")
        if not plan_rec.get("confirmed"):
            raise ppt_client.PptRenderError("仅允许基于已确认的当前落地规划版本生成 PPT，请先确认最新规划版本。", code="unconfirmed_plan")
        deck = plan.build_plan_deck(plan_rec, st)
        plan_rec["deck"] = deck
        if deck.get("meta", {}).get("template") != "aidea-plan-v1" or deck.get("meta", {}).get("plan_id") != plan_rec["plan_id"]:
            raise ppt_client.PptRenderError("仅允许基于已确认的当前落地规划版本生成 PPT，请先确认最新规划版本。", code="unconfirmed_plan")

        cache_key = _ppt_cache_key(task.context_id, plan_rec, deck)
        if cache_key in _PPT_MEM_CACHE:
            data = _PPT_MEM_CACHE[cache_key]
            info = {"mode": "cache", "bytes": len(data)}
        else:
            await self._progress(up, task, f"正在按已确认规划（{plan_rec['version']}）渲染可编辑 PPT…")
            data, info = await ppt_client.render(deck)
            if len(_PPT_MEM_CACHE) > 32:
                _PPT_MEM_CACHE.pop(next(iter(_PPT_MEM_CACHE)), None)
            _PPT_MEM_CACHE[cache_key] = data

        st["timings"]["render"] = info
        brand_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", plan_rec["brand"]).strip("_") or "brand"
        filename = f"{brand_slug}_{plan_rec['scenario_id']}_plan_{plan_rec['version']}.pptx"

        lead_msg = (
            f"{prefix}已按已确认规划 **`{plan_rec['version']}`**（场景：{plan_rec['scenario_name']}）生成可编辑 PPT。"
            "如需继续调整规划内容，可直接告诉我修改点以生成新版本；如需换其他品牌评估可点「换一个官网再试」。"
        )
        parts: list[Part] = [ui.text_part(lead_msg)]
        parts += await self._emit_file_bundle(st, data, filename, ppt_client.PPTX_MIME, f"规划 PPT ({plan_rec['version']})")
        parts += ui.to_parts("", ui.plan_card(plan_rec["scenario_name"], plan_rec["plan_id"], plan_rec["version"], True))
        parts += ui.to_parts("", ui.restart_card())

        st["rendered_ppts"][plan_rec["plan_id"]] = {"filename": filename, "rendered_at": time.time()}
        st["stage"] = "done"
        log.info(
            "AIDEA_PPT %s",
            json.dumps({
                "domain": guards.site_host(st.get("site_url", "")),
                "scenario_id": plan_rec["scenario_id"],
                "version": plan_rec["version"],
                "template": deck["meta"]["template"],
                "bytes": len(data),
            }, ensure_ascii=False),
        )
        logging.getLogger("aidea").info("AIDEA_TIMINGS %s", json.dumps(st["timings"], ensure_ascii=False, default=str))
        return parts

    def _current_card(self, st: dict) -> list[Part]:
        stage = st.get("stage", "start")
        if stage == "r1":
            return ui.to_parts("", ui.r1_form(st["diagnosis"], st["prefill"], draft=st.get("r1_draft")))
        if stage == "r2":
            return ui.to_parts("", ui.r2_form(st["answers"]["pain1"], st["goal_guess"], st["prefill"]["assets"], st["answers"].get("pain2"), draft=st.get("r2_draft")))
        if stage == "result":
            return ui.to_parts("", ui.result_card(st["top_lines"]))
        if stage == "select":
            pend = st.get("pending_selection") or {}
            idx = pend.get("slot_index", 0)
            sl = st["slots"][idx] if st.get("slots") and idx < len(st["slots"]) else None
            if sl:
                cand_title = content._slot_name(sl, st["answers"])
                return ui.to_parts("", ui.select_confirm_card(cand_title, idx, sl.get("options") if sl["level"] == "L1" else None, pend.get("l2_id")))
            return ui.to_parts("", ui.result_card(st.get("top_lines", [])))
        if stage == "consult" and st.get("selected_scenario"):
            return ui.to_parts("", ui.consult_card(st["selected_scenario"]["name"], len(st["consult_memory"]["constraints"])))
        if stage in ("plan", "done") and st.get("selected_scenario"):
            cur_plan, p_status = state.get_current_plan(st)
            if p_status == "ok" and cur_plan:
                return ui.to_parts(
                    "",
                    ui.plan_card(
                        cur_plan["scenario_name"],
                        cur_plan["plan_id"],
                        cur_plan["version"],
                        bool(cur_plan.get("confirmed")),
                        degraded=plan.is_degraded_plan(cur_plan),
                    ),
                )
            return ui.to_parts("", ui.consult_card(st["selected_scenario"]["name"], len(st["consult_memory"]["constraints"])))
        if stage == "done":
            return ui.to_parts("", ui.restart_card())
        return ui.to_parts("", ui.start_form())

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise ServerError(error=UnsupportedOperationError())


def anon_answers(st: dict, sel: dict) -> dict:
    """Anonymized answer log (user decision 2026-11-13): option codes, Top 3 scenario IDs, defaults used, domain only.
    Never logs free text (other1/other2), pasted basics, consult memory, plan body, notes or full URLs."""
    a = st.get("answers", {})
    ids = [(s["item"] if s["level"] == "L2" else s["lead"])["id"] for s in sel["slots"]]
    return {
        "domain": guards.site_host(st.get("site_url", "")),
        "codes": {k: a.get(k) for k in ("category", "channels", "pain1", "pain2", "subpain", "goal", "data", "assets", "team", "tech", "stage")},
        "provenance": {k: v for k, v in st.get("provenance", {}).items()},
        "defaults_used": a.get("defaults_used", []),
        "custom_text_used": {
            "r1": any(n.startswith("自定义补充（第 1 步）") for n in st.get("notes", [])),
            "r2": any(n.startswith("自定义补充（第 2 步）") for n in st.get("notes", [])),
        },
        "top3": ids,
        "levels": [s["level"] for s in sel["slots"]],
        "pain2_rule": sel.get("pain2_rule"),
        "access_issue": (st.get("diagnosis") or {}).get("access_issue", ""),
    }
