from pydantic import BaseModel


class RepoInfo(BaseModel):
    full_name: str
    default_branch: str
    parent_full_name: str
    parent_default_branch: str
    html_url: str


class CommitInfo(BaseModel):
    sha: str
    message: str
    author: str
    date: str
    html_url: str


class DiffResult(BaseModel):
    repo: RepoInfo
    status: str
    behind_by: int
    ahead_by: int
    behind_commits: list[CommitInfo]
    ahead_commits: list[CommitInfo]
    error_message: str | None = None


class SyncResult(BaseModel):
    repo_full_name: str
    success: bool
    merge_type: str | None = None
    message: str
    error_code: str | None = None


class DeleteResult(BaseModel):
    repo_full_name: str
    success: bool
    message: str
    error_code: str | None = None


class SkippedRepo(BaseModel):
    full_name: str
    reason: str


class UserRepo(BaseModel):
    full_name: str
    name: str
    owner: str
    description: str | None = None
    private: bool = False
    fork: bool = False
    archived: bool = False
    disabled: bool = False
    language: str | None = None
    stargazers_count: int = 0
    default_branch: str = "main"
    html_url: str
    updated_at: str | None = None
    can_manage: bool = False


class StarredRepo(BaseModel):
    full_name: str
    owner: str
    description: str | None = None
    language: str | None = None
    stargazers_count: int = 0
    html_url: str
    updated_at: str | None = None


class RenameResult(BaseModel):
    repo_full_name: str
    new_full_name: str | None = None
    success: bool
    message: str
    error_code: str | None = None
