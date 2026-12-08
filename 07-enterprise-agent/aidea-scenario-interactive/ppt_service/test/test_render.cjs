// Contract tests: sample renders 10 slides; schema rejects bad input; no CTA/Thank-You text; no third-party assets.
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const JSZip = require("jszip");
const { renderDeck, validate, SCHEMA, PLAN_SCHEMA, PLAN_TEMPLATE_ID } = require("../render.cjs");
(async () => {
  const sample = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "samples", "petlibro_fictional.json"), "utf8"));
  assert.deepStrictEqual(validate(sample, SCHEMA), []);
  const buf = await renderDeck(sample);
  const zip = await JSZip.loadAsync(buf);
  const slides = Object.keys(zip.files).filter((f) => /^ppt\/slides\/slide\d+\.xml$/.test(f));
  assert.strictEqual(slides.length, 10, "exactly 10 slides");
  let allText = "";
  for (const f of slides) allText += await zip.file(f).async("string");
  for (const banned of ["黏贴个人联系方式", "Thank You", "联系我们", "预约", "THANK"]) assert(!allText.includes(banned), `banned text: ${banned}`);
  const media = Object.keys(zip.files).filter((f) => f.startsWith("ppt/media/"));
  for (const m of media) assert(!/deloitte/i.test(m), `third-party asset in pptx: ${m}`);
  // stress (all fields at max length) must still validate and render
  const stress = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "samples", "stress_maxlen.json"), "utf8"));
  assert.deepStrictEqual(validate(stress, SCHEMA), []);
  await renderDeck(stress);
  // schema rejects too-long / wrong enums / missing pages
  const bad = JSON.parse(JSON.stringify(sample));
  bad.top3.rows[0].reason = "很长".repeat(40);
  bad.metrics.rows[0].direction = "提升 20%";
  delete bad.risks;
  const errs = validate(bad, SCHEMA);
  assert(errs.some((e) => e.includes("reason")) && errs.some((e) => e.includes("direction")) && errs.some((e) => e.includes("risks")));
  await assert.rejects(renderDeck(bad), (e) => e.status === 422);

  // New confirmed-plan deck template (aidea-plan-v1): 12 editable slides covering all 13 sections
  const planDeck = {
    meta: {
      template: PLAN_TEMPLATE_ID,
      brand: "Petlibro",
      scenario_id: "S09-1",
      scenario_name: "商品评论挖掘｜对应「转化率低」",
      plan_id: "S09-1-v2",
      plan_version: "v2",
      version_label: "生成日期 2026-11-19",
      sample_label: "内部测试版",
    },
    cover: {
      title: "Petlibro｜商品评论挖掘落地规划",
      subtitle: "基于已确认落地规划（v2）生成的可编辑实施演示稿",
      basis: "依据：petlibro.com 公开信息、客户咨询约束与已确认规划 v2",
      org: "飞书深诺 Meet Social｜AI Workshop 内部测试版",
    },
    goals_scope: {
      goals: ["围绕网站转化目标，结构化提炼评论核心关注点与购买顾虑", "辅助优化主推商品详情页卖点表达与常见疑问解答"],
      in_scope: ["独立站主推商品公开评论与导出评论文本归纳", "详情页卖点与 FAQ 改写初稿生成及人工复核"],
      out_of_scope: ["客户约束：不接广告平台自动投放", "暂不自动修改线上商品页，须经负责人审核发布"],
    },
    state_assumptions: {
      facts: ["官网商品页展示评论、规格与 FAQ（来自官网）", "客户确认：不接广告平台自动投放"],
      assumptions: ["假设主力商品评论可按 CSV 格式手工导出", "假设团队具备基础 GA4 转化追踪观察能力"],
      unknowns: ["评论历史沉淀数据量与字段完整度待确认", "详情页改版内部审批链路与法务要求待确认"],
    },
    process: {
      steps: [
        { name: "数据导出脱敏", trigger_input: "按周期导出主力品评论并去除昵称邮箱", role: "运营专员", review_gate: "核查字段与脱敏完整性" },
        { name: "AI 主题归纳", trigger_input: "脱敏评论文本与分类标签框架", role: "AI 助手", review_gate: "抽样核对原文引用真实性" },
        { name: "页面改写初稿", trigger_input: "高频购买顾虑清单与品牌规范", role: "AI 助手", review_gate: "校验卖点准确性与语气" },
        { name: "人工终审上线", trigger_input: "改写候选稿与合规检查单", role: "业务负责人", review_gate: "签字确认后手工更新页面" },
        { name: "效果对比复盘", trigger_input: "上线前后页面表现与评论反馈", role: "运营与负责人", review_gate: "复盘有效卖点并归档版本" },
      ],
    },
    human_ai: {
      ai_does: ["对脱敏评论按使用场景、正向卖点与顾虑主题聚类", "结合品牌规范起草详情页 FAQ 与卖点优化候选文案"],
      human_does: ["核实 AI 归纳主题是否与原始评论语境一致", "审批定稿文案并决定是否在独立站商品页上线"],
      rules_do: ["导入前自动执行敏感信息过滤与格式校验", "按版本号归档每次提示词、输入批次与人工修改记录"],
      guardrail_note: "控制红线：AI 仅产出分析与文案初稿，不直接改写线上系统；严格遵守「不接广告平台自动投放」约束",
    },
    data_systems: {
      data_rows: [
        { item: "商品评论导出表", source: "电商后台或评论工具", status: "已具备", note: "手工导出 CSV，去除个人标识" },
        { item: "结构化商品目录", source: "独立站后台", status: "已具备", note: "关联主推商品卖点与规格" },
        { item: "品牌规范与禁用词表", source: "品牌与市场团队", status: "需补充", note: "试点前整理核定" },
        { item: "页面行为分析底座", source: "网站分析工具", status: "待确认", note: "核对详情页转化事件口径" },
      ],
      systems: "独立站后台、评论管理工具、网站分析工具与内部文档协作平台（不绑定特定付费供应商）",
      integration: "起步阶段采用手工导出文件与离线处理，验证有效后再评估只读接口同步",
    },
    security: {
      items: [
        { topic: "顾客隐私脱敏", control: "导入模型前剥离邮箱、电话、订单号与个人账号标识" },
        { topic: "最小权限访问", control: "仅授权试点运营与审核负责人访问评论数据包与初稿库" },
        { topic: "发布合规门禁", control: "涉及功效、保修或政策表述必须与官方条款逐字核对" },
        { topic: "审计与留痕", control: "保留每次生成的输入批次号、规划版本号与审核人记录" },
      ],
    },
    phases: {
      items: [
        { name: "准备阶段", goal: "锁定试点商品范围与脱敏审核标准", dependency: "评论导出权限与品牌规范确认", actions: ["选定试点商品并导出脱敏评论样本", "制定分类标签与人工审核检查表"], exit: "样本数据就绪且审核标准获确认" },
        { name: "小范围试点", goal: "跑通评论归纳到页面改写人工闭环", dependency: "准备阶段样本与审核人到位", actions: ["执行 AI 归纳并人工抽检准确性", "上线经审批的详情页优化文案"], exit: "试点文案通过终审并完成上线观察" },
        { name: "复盘与扩展", goal: "评估试点方向表现并沉淀标准作业流程", dependency: "完成试点观察与基线对比", actions: ["对比试点前后页面转化方向变化", "决定是否扩展至更多核心商品线"], exit: "复盘报告获业务负责人确认" },
      ],
      timeline_note: "工期与排期：待确认（需结合业务排期与团队资源核定，本规划不预设固定周数）",
    },
    roles: {
      rows: [
        { role: "业务负责人", responsibility: "确认试点范围、审批上线文案、把控阶段准出决策", stage_focus: "立项确认与终审复盘" },
        { role: "独立站运营", responsibility: "导出评论数据、组织卖点落地更新与日常数据跟踪", stage_focus: "全阶段执行推进" },
        { role: "内容与品牌审核", responsibility: "把关品牌调性、产品事实准确性与合规表述", stage_focus: "准备与试点审核" },
        { role: "数据与技术支持", responsibility: "协助数据脱敏脚本检查与页面埋点口径核对", stage_focus: "准备与复盘支持" },
      ],
    },
    delivery_acceptance: {
      deliverables: ["脱敏评论样本集与主题分类词典", "主推商品购买顾虑洞察简报与原文索引", "详情页卖点与 FAQ 改写定稿及审核记录", "试点复盘小结与后续扩展建议"],
      acceptance: ["抽检归纳结论均有真实评论支撑，无编造事实", "上线文案全部通过品牌与负责人双重审核", "实验对照口径清晰且可复现"],
      budget_note: "预算与资源投入：待确认（需客户按内部人力排期与工具采购规范核定）",
    },
    measurement: {
      metrics: [
        { name: "试点页面转化率", direction: "上升", experiment: "试点前基线 vs 试点期同页对比", why: "对应核心痛点「转化率低」" },
        { name: "复购率", direction: "上升", experiment: "同期人群观察（中期辅助跟踪）", why: "回应次要痛点「复购留存低」" },
        { name: "AI 初稿人工通过情况", direction: "上升", experiment: "批次审核记录统计", why: "衡量提示词与规范迭代质量" },
      ],
      kpi_note: "KPI 目标值：待确认（需先读取历史基线数据后由业务方设定，当前不编造具体目标值）",
    },
    risks_open: {
      risks: ["历史评论偏少或集中在物流售后，可能限制卖点提炼深度", "页面同期若有大促改价，会干扰转化方向归因", "审核人力投入不足可能导致初稿积压"],
      rollback: "若试点文案上线后页面表现异常或收到负面反馈，立即在独立站后台一键恢复上线前备份版本，并退回纯人工撰写流程",
      open_questions: ["试点首批覆盖的具体商品线待确认", "具体实施排期与里程碑时间待确认", "项目预算与内部人力投入配比待确认", "历史转化率基线与具体 KPI 目标值待确认"],
      disclaimer: sample.risks.disclaimer,
    },
  };
  assert.deepStrictEqual(validate(planDeck, PLAN_SCHEMA), []);
  const planBuf = await renderDeck(planDeck);
  const planZip = await JSZip.loadAsync(planBuf);
  const planSlides = Object.keys(planZip.files).filter((f) => /^ppt\/slides\/slide\d+\.xml$/.test(f));
  assert.strictEqual(planSlides.length, 12, "plan deck has 12 slides");
  let planText = "";
  for (const f of planSlides) planText += await planZip.file(f).async("string");
  assert(planText.includes("v2") && planText.includes("不接广告平台自动投放") && planText.includes("待确认"));
  for (const banned of ["黏贴个人联系方式", "Thank You", "联系我们", "预约", "THANK"]) assert(!planText.includes(banned), `banned text in plan ppt: ${banned}`);
  const badPlan = JSON.parse(JSON.stringify(planDeck));
  delete badPlan.security;
  await assert.rejects(renderDeck(badPlan), (e) => e.status === 422);

  console.log(`ok: 10p (${buf.length}B) + 12p plan (${planBuf.length}B), ${media.length} media files; schema rejections ok`);
})().catch((e) => { console.error(e); process.exit(1); });
