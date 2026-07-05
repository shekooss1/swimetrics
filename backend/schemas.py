"""
Response / request schemas for the Swimettrics API.

The `AnalysisReport` shape mirrors the finswim coaching report (see
coaching/finswim_coach.py) but with camelCase field names and a normalised
status enum, so the React frontend can consume it directly.
"""
from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

# Normalised status enum used by both the overall score and each dimension.
# green = good, blue = developing, amber = watch, red = needs work
Status = str  # one of: "good" | "developing" | "watch" | "needs work"


class Dimension(BaseModel):
    name: str
    score: Optional[int] = None
    status: Status
    detail: str
    lowConfidence: bool = False


class SymmetryNote(BaseModel):
    label: str
    detail: str


class DrillItem(BaseModel):
    name: str
    category: str
    description: str
    prescription: str
    evidence: Optional[str] = None  # research-grounded rationale (the "why")


class CoachingNote(BaseModel):
    """Plain-language coaching note assembled locally from the measured numbers
    (see coaching/narrate.py). No external API — deterministic and grounded."""
    text: str
    source: str = "local-template"


class PoseFrame(BaseModel):
    """One frame of the skeleton: t seconds into the clip + a point per keypoint,
    each [x, y, visibility] with x/y normalised to 0..1 of the video frame."""
    t: float
    points: List[List[float]]


class PoseOverlay(BaseModel):
    """Per-frame keypoints for drawing a skeleton over the video. `demo=True`
    means these are illustrative synthetic points, not tracked from the footage."""
    fps: float
    width: int
    height: int
    keypointNames: List[str] = Field(default_factory=list)
    skeleton: List[List[int]] = Field(default_factory=list)
    frames: List[PoseFrame] = Field(default_factory=list)
    demo: bool = False


class AnalysisReport(BaseModel):
    title: str
    overallScore: Optional[int] = None
    overallStatus: Status
    side: str
    topFix: Optional[str] = None
    dimensions: List[Dimension] = Field(default_factory=list)
    faults: List[str] = Field(default_factory=list)
    strengths: List[str] = Field(default_factory=list)
    symmetry: List[SymmetryNote] = Field(default_factory=list)
    drills: List[DrillItem] = Field(default_factory=list)
    confidenceNote: Optional[str] = None
    coachingNote: Optional[CoachingNote] = None
    pose: Optional[PoseOverlay] = None


class EmailRequest(BaseModel):
    """Body for POST /api/analyze/email — email an already-computed report."""
    email: str
    report: AnalysisReport

    @field_validator("email")
    @classmethod
    def _basic_email(cls, v: str) -> str:
        return _validate_email(v)


# --- auth -------------------------------------------------------------------

def _validate_email(v: str) -> str:
    """Light email sanity check (avoids the email-validator dependency)."""
    v = (v or "").strip()
    if "@" not in v or "." not in v.split("@")[-1] or len(v) < 5:
        raise ValueError("Please enter a valid email address.")
    return v


def _validate_password(v: str) -> str:
    """Shared password policy — enforced server-side (mirrored on the client)."""
    v = v or ""
    if len(v) < 8:
        raise ValueError("Password must be at least 8 characters.")
    if not any(c.isalpha() for c in v):
        raise ValueError("Password must contain at least one letter.")
    if not any(c.isdigit() for c in v):
        raise ValueError("Password must contain at least one number.")
    return v


class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return _validate_email(v)

    @field_validator("password")
    @classmethod
    def _password(cls, v: str) -> str:
        return _validate_password(v)


class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str
    password: str
    # The client asks for a role + code; the SERVER decides the actual role.
    role: str = "swimmer"
    adminCode: str = ""

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return _validate_email(v)

    @field_validator("password")
    @classmethod
    def _password(cls, v: str) -> str:
        return _validate_password(v)


class LoginRequest(BaseModel):
    email: str
    password: str


class ForgotPasswordRequest(BaseModel):
    email: str

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return _validate_email(v)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=8)
    password: str

    @field_validator("password")
    @classmethod
    def _password(cls, v: str) -> str:
        return _validate_password(v)


class UserOut(BaseModel):
    id: Optional[int] = None
    name: str
    email: str
    role: str = "swimmer"
    age: Optional[int] = None
    strokeSpecialty: Optional[str] = None
    club: Optional[str] = None
    location: Optional[str] = None
    profileImage: Optional[str] = None
    signupDate: Optional[str] = None
    analysisStatus: str = "pending"
    hasVideo: bool = False


class UserDetail(UserOut):
    """A user plus their saved analyzer output (report + body-point overlay)."""
    report: Optional[dict] = None
    track: Optional[dict] = None


class ProfileUpdate(BaseModel):
    """Fields a user (or an admin) may edit on a profile. All optional."""
    name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    age: Optional[int] = Field(default=None, ge=0, le=120)
    strokeSpecialty: Optional[str] = Field(default=None, max_length=80)
    club: Optional[str] = Field(default=None, max_length=120)
    location: Optional[str] = Field(default=None, max_length=120)
    profileImage: Optional[str] = Field(default=None, max_length=500)


# Admins edit only profile fields (role is decided at sign-up by the access
# code, never re-assigned through the edit form).
AdminUserUpdate = ProfileUpdate


class AuthResponse(BaseModel):
    token: str
    user: UserOut
