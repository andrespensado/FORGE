
from ._common import ContractModel, JsonObject
from .ToolSpec import ToolSpec
from .ValidationReport import ValidationReport

class ToolRetrievalResult(ContractModel):
    latest_approved_version: ToolSpec | None
    latest_version: ToolSpec
    latest_validation_report : ValidationReport | None