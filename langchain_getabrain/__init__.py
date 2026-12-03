"""LangChain integration for GetABrain: ask verified humans a question."""

from importlib import metadata

from langchain_getabrain.tools import GetABrainAskTool, GetABrainGetAnswersTool

try:
    __version__ = metadata.version(__package__ or "langchain-getabrain")
except metadata.PackageNotFoundError:
    __version__ = ""

__all__ = ["GetABrainAskTool", "GetABrainGetAnswersTool", "__version__"]
