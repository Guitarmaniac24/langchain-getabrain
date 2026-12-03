"""LangChain standard unit tests for the GetABrain tools."""

from __future__ import annotations

from langchain_tests.unit_tests import ToolsUnitTests

from langchain_getabrain import GetABrainAskTool, GetABrainGetAnswersTool


class TestGetABrainAskToolStandard(ToolsUnitTests):
    @property
    def tool_constructor(self) -> type[GetABrainAskTool]:
        return GetABrainAskTool

    @property
    def tool_constructor_params(self) -> dict:
        return {"api_key": "gab_k_test", "api_secret": "gab_s_test"}

    @property
    def tool_invoke_params_example(self) -> dict:
        return {"question": "Is this headline clear?", "query_type": "yes_no"}


class TestGetABrainGetAnswersToolStandard(ToolsUnitTests):
    @property
    def tool_constructor(self) -> type[GetABrainGetAnswersTool]:
        return GetABrainGetAnswersTool

    @property
    def tool_constructor_params(self) -> dict:
        return {"api_key": "gab_k_test", "api_secret": "gab_s_test"}

    @property
    def tool_invoke_params_example(self) -> dict:
        return {"query_id": "q_1"}
