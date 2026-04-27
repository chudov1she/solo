from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TaskStatus = Literal["pending", "processing", "completed", "warning", "failed", "stopped"]
TaskStage = Literal["queued", "parsing", "api_lookup", "map_generation", "excel_build", "done", "error", "stopped"]
TaskSource = Literal["text", "file"]
TaskLogLevel = Literal["info", "warning", "error"]


class TaskErrorOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    cadastral_number: str = Field(alias="cadastralNumber")
    message: str


class TaskLogEntryOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    at: str
    level: TaskLogLevel
    message: str
    stage: TaskStage | None = None
    cadastral_number: str | None = Field(default=None, alias="cadastralNumber")


class TaskResultPreviewSheetOut(BaseModel):
    name: str
    rows: list[list[str]]


class TaskResultPreviewOut(BaseModel):
    sheets: list[TaskResultPreviewSheetOut]


class TaskOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    source: TaskSource
    source_text: str | None = Field(default=None, alias="sourceText")
    source_file_name: str | None = Field(default=None, alias="sourceFileName")
    source_file_url: str | None = Field(default=None, alias="sourceFileUrl")
    source_file_names: list[str] | None = Field(default=None, alias="sourceFileNames")
    source_file_urls: list[str] | None = Field(default=None, alias="sourceFileUrls")
    status: TaskStatus
    stage: TaskStage
    title: str
    created_by: str | None = Field(default=None, alias="createdBy")
    created_at: str = Field(alias="createdAt")
    updated_at: str = Field(alias="updatedAt")
    cadastral_numbers: list[str] = Field(alias="cadastralNumbers")
    processed_count: int = Field(alias="processedCount")
    successful_count: int = Field(alias="successfulCount")
    failed_count: int = Field(alias="failedCount")
    progress: int
    report_name: str | None = Field(default=None, alias="reportName")
    result_file_url: str | None = Field(default=None, alias="resultFileUrl")
    has_partial_result: bool | None = Field(default=None, alias="hasPartialResult")
    result_preview: TaskResultPreviewOut | None = Field(default=None, alias="resultPreview")
    errors: list[TaskErrorOut]
    logs: list[TaskLogEntryOut] | None = None


class TaskCreateResponse(BaseModel):
    task: TaskOut

