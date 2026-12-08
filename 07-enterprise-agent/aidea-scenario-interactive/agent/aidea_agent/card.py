from a2a.types import AgentCapabilities, AgentCard, AgentSkill
from a2ui.a2a import get_a2ui_agent_extension

from . import ui
from .delivery import HTML_MIME, MD_MIME
from .ppt_client import PPTX_MIME


def build_card(base_url: str) -> AgentCard:
    ext = get_a2ui_agent_extension(ui.VERSION, supported_catalog_ids=[ui.CATALOG_ID])
    return AgentCard(
        name="AI化营销场景识别",
        description=("基于官网公开信息做方向性网站诊断，结合业务痛点计算 Top 3 AI 化营销场景，"
                     "支持选定单场景深入咨询、生成版本化详细落地规划（MD/HTML），并按已确认规划生成可编辑 PPT。"),
        url=base_url,
        version="0.2.0",
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain", MD_MIME, HTML_MIME, PPTX_MIME],
        capabilities=AgentCapabilities(streaming=True, extensions=[ext]),
        skills=[AgentSkill(id="aidea_scenario_scan", name="AI 化营销场景识别与落地规划",
                           description="官网方向性诊断 → Top 3 场景 → 选定单场景咨询 → 详细落地规划（MD/HTML） → 按确认版本生成 PPT",
                           tags=["aidea", "workshop", "marketing", "a2ui", "planning"],
                           examples=["https://petlibro.com/", "帮我看看我们官网适合做哪些 AI 营销场景"])],
    )
