from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Optional, List, Any, Dict, Union, Literal
from urllib.parse import urlparse
import re


EMAIL_REGEX = r"^[\w\.-]+@[\w\.-]+\.\w+$"

class RegisterRequest(BaseModel):
    fullName: str = Field(..., min_length=3, max_length=100, description="Full Name of applicant")
    email: str = Field(..., min_length=5, max_length=150, description="Corporate or personal business email")
    phone: str = Field(..., min_length=10, max_length=20, description="10-digit Indian mobile number")
    accountType: str = Field(..., max_length=40, description="'Franchise Owner' or 'Branch Manager'")
    orgName: Optional[str] = Field(None, max_length=150, description="Business legal entity or firm name")
    branchName: Optional[str] = Field(None, max_length=120, description="Branch or territory name")
    location: Optional[str] = Field(None, max_length=120, description="City / state location")
    licenseType: Optional[str] = Field(None, max_length=80, description="License category e.g. Standard Unit Franchise")
    authCode: Optional[str] = Field(None, max_length=60, description="Invitation or authorization code for managers")
    # bcrypt only uses the first 72 bytes, so longer inputs are rejected rather than silently truncated.
    password: str = Field(..., min_length=8, max_length=72, description="Account password (8-72 chars)")
    verifyWithOtp: Optional[bool] = Field(False, description="Enable email OTP verification step during self-registration")

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        clean = v.strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", clean):
            raise ValueError("Invalid email format")
        return clean

class LoginRequest(BaseModel):
    email: str = Field(..., max_length=150)
    password: str = Field(..., min_length=1, max_length=72)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        clean = v.strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", clean):
            raise ValueError("Invalid email format")
        return clean

class ApproveRequest(BaseModel):
    # `reviewed_by` is kept for backward compatibility but is IGNORED by the backend: the
    # reviewer is always the authenticated Super Admin, so it cannot be spoofed.
    reviewed_by: Optional[str] = None
    notes: Optional[str] = Field(None, max_length=500)
    # Optional explicit assignment by the approving administrator. When omitted the legacy
    # behaviour (derive from the requested branch name) is used.
    franchiseId: Optional[int] = Field(None, ge=1)
    branchId: Optional[int] = Field(None, ge=1)

class RejectRequest(BaseModel):
    reason: Optional[str] = Field("Application does not meet franchise qualification criteria", max_length=500)
    reviewed_by: Optional[str] = None  # ignored - see ApproveRequest

class UserResponse(BaseModel):
    id: int
    email: str
    name: str
    role: str
    title: Optional[str] = None
    phone: Optional[str] = None
    franchiseId: Optional[int] = None
    franchiseName: Optional[str] = None
    branchId: Optional[int] = None
    branchName: Optional[str] = None
    city: Optional[str] = None
    emailVerified: bool = True
    assignedModules: Optional[List[str]] = None

class LoginResponse(BaseModel):
    success: bool
    token: str
    user: UserResponse
    isDemo: bool = False

class RegistrationResponse(BaseModel):
    success: bool
    status: str
    referenceId: str
    submittedAt: str
    message: str
    email: Optional[str] = None
    emailVerificationRequired: bool = False
    emailVerified: bool = False
    otpExpiresAt: Optional[str] = None
    resendCooldownSeconds: Optional[int] = None

class CreateStaffRequest(BaseModel):
    fullName: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=5, max_length=150)
    phone: str = Field(..., min_length=10, max_length=20)
    role: str = "Staff"
    title: str = Field("Travel Consultant", max_length=100)
    branchId: int = Field(..., ge=1)
    # No shared default password. If omitted, the backend sends an email invitation when
    # real SMTP is configured or generates a random one-time temporary password otherwise.
    password: Optional[str] = Field(None, min_length=8, max_length=72)
    deliveryMode: Optional[Literal["auto", "invitation", "temporary_password"]] = "auto"

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        clean = v.strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", clean):
            raise ValueError("Invalid email format")
        return clean

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        if not (re.search(r"[a-z]", v) and re.search(r"[A-Z]", v) and re.search(r"\d", v)):
            raise ValueError("Password must contain an uppercase letter, a lowercase letter and a number.")
        return v


# ==============================================================================
# MODULE 1: FRANCHISE & BRANCH MANAGEMENT SCHEMAS
# ==============================================================================

FRANCHISE_STATUSES = ["Active", "Inactive", "Suspended"]

class FranchiseCreate(BaseModel):
    franchiseName: str = Field(..., min_length=3, max_length=120)
    code: Optional[str] = Field(None, max_length=30)
    headquarters: Optional[str] = Field(None, max_length=120)
    status: Optional[str] = "Active"
    ownerId: Optional[int] = Field(None, ge=1)

    @field_validator("code")
    @classmethod
    def validate_code(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        clean = v.strip().upper()
        if not re.match(r"^[A-Z0-9\-]{3,30}$", clean):
            raise ValueError("Code may only contain letters, digits and hyphens (3-30 characters).")
        return clean

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> str:
        clean = (v or "Active").strip().title()
        if clean not in FRANCHISE_STATUSES:
            raise ValueError(f"Status must be one of: {', '.join(FRANCHISE_STATUSES)}")
        return clean

class FranchiseUpdate(BaseModel):
    franchiseName: Optional[str] = Field(None, min_length=3, max_length=120)
    code: Optional[str] = Field(None, max_length=30)
    headquarters: Optional[str] = Field(None, max_length=120)
    status: Optional[str] = None
    ownerId: Optional[int] = Field(None, ge=1)

    @field_validator("code")
    @classmethod
    def validate_code(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        clean = v.strip().upper()
        if not re.match(r"^[A-Z0-9\-]{3,30}$", clean):
            raise ValueError("Code may only contain letters, digits and hyphens (3-30 characters).")
        return clean

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        clean = v.strip().title()
        if clean not in FRANCHISE_STATUSES:
            raise ValueError(f"Status must be one of: {', '.join(FRANCHISE_STATUSES)}")
        return clean

class BranchCreate(BaseModel):
    branchName: str = Field(..., min_length=2, max_length=120)
    city: Optional[str] = Field(None, max_length=100)
    franchiseId: int = Field(..., ge=1)

class BranchUpdate(BaseModel):
    branchName: Optional[str] = Field(None, min_length=2, max_length=120)
    city: Optional[str] = Field(None, max_length=100)
    isActive: Optional[bool] = None

class AssignManagerRequest(BaseModel):
    userId: int = Field(..., ge=1)

class ChatRequest(BaseModel):
    message: str
    context: Optional[dict] = None
    selectedBranch: Optional[Union[int, str]] = None
    branch_id: Optional[int] = None

class ChatResponse(BaseModel):
    reply: str
    data_scope: str
    authorized_role: str
    records_accessed: Optional[int] = 0
    is_demo: bool = True
    agent_source: Optional[Literal["AI_GENERATED", "RULE_BASED_FALLBACK"]] = None
    tools_used: Optional[List[str]] = None
    mode: Optional[str] = None
    proposed_action: Optional[dict] = None


# ==============================================================================
# MILESTONE 2: CUSTOMER ENGAGEMENT & MARKETING SCHEMAS
# ==============================================================================

class CustomerCreate(BaseModel):
    fullName: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=5, max_length=150)
    phone: Optional[str] = Field(None, max_length=25)
    city: Optional[str] = Field(None, max_length=100)
    tier: Optional[str] = Field("Bronze", max_length=20)
    status: Optional[str] = Field("Active", max_length=20)
    preferredDestinations: Optional[str] = Field(None, max_length=500)
    branchId: Optional[int] = None
    assignedStaffId: Optional[int] = None
    notes: Optional[str] = Field(None, max_length=1000)
    communicationConsent: Optional[bool] = False
    communicationPreferences: Optional[Dict[str, bool]] = Field(
        default_factory=lambda: {"email": False, "sms": False, "whatsapp": False}
    )
    consentDate: Optional[str] = None

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, v: str) -> str:
        clean = v.strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", clean):
            raise ValueError("Invalid email format.")
        return clean

    @field_validator("phone")
    @classmethod
    def validate_phone_format(cls, v: Optional[str]) -> Optional[str]:
        if not v or not v.strip():
            return None
        clean = v.strip()
        digits = re.sub(r"[\s\-\(\)]", "", clean)
        if digits.startswith("+91"):
            digits = digits[3:]
        elif digits.startswith("91") and len(digits) == 12:
            digits = digits[2:]
        elif digits.startswith("0") and len(digits) == 11:
            digits = digits[1:]
        if not re.match(r"^[6-9]\d{9}$", digits):
            raise ValueError("Invalid Indian mobile number. Must be a valid 10-digit number starting with 6, 7, 8, or 9.")
        return f"+91 {digits[:5]} {digits[5:]}"

    @model_validator(mode="after")
    def validate_consent_logic(self):
        # Do not allow any channel preference to be True if communicationConsent is False
        if not self.communicationConsent:
            if self.communicationPreferences:
                for channel, opted_in in self.communicationPreferences.items():
                    if opted_in:
                        raise ValueError(f"Cannot opt in to '{channel}' when communication consent is absent.")
            self.communicationPreferences = {"email": False, "sms": False, "whatsapp": False}
        return self

class CustomerUpdate(BaseModel):
    fullName: Optional[str] = Field(None, min_length=2, max_length=100)
    email: Optional[str] = Field(None, min_length=5, max_length=150)
    phone: Optional[str] = Field(None, max_length=25)
    city: Optional[str] = Field(None, max_length=100)
    tier: Optional[str] = Field(None, max_length=20)
    status: Optional[str] = Field(None, max_length=20)
    totalSpend: Optional[float] = None
    bookingsCount: Optional[int] = None
    loyaltyPoints: Optional[int] = None
    preferredDestinations: Optional[str] = Field(None, max_length=500)
    branchId: Optional[int] = None
    assignedStaffId: Optional[int] = None
    notes: Optional[str] = Field(None, max_length=1000)
    communicationConsent: Optional[bool] = None
    communicationPreferences: Optional[Dict[str, bool]] = None
    consentDate: Optional[str] = None

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        clean = v.strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", clean):
            raise ValueError("Invalid email format.")
        return clean

    @field_validator("phone")
    @classmethod
    def validate_phone_format(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        clean = v.strip()
        digits = re.sub(r"[\s\-\(\)]", "", clean)
        if digits.startswith("+91"):
            digits = digits[3:]
        elif digits.startswith("91") and len(digits) == 12:
            digits = digits[2:]
        elif digits.startswith("0") and len(digits) == 11:
            digits = digits[1:]
        if not re.match(r"^[6-9]\d{9}$", digits):
            raise ValueError("Invalid Indian mobile number. Must be a valid 10-digit number starting with 6, 7, 8, or 9.")
        return f"+91 {digits[:5]} {digits[5:]}"

    @model_validator(mode="after")
    def validate_consent_update_logic(self):
        if self.communicationConsent is False:
            if self.communicationPreferences:
                for channel, opted_in in self.communicationPreferences.items():
                    if opted_in:
                        raise ValueError(f"Cannot opt in to '{channel}' when communication consent is absent.")
            self.communicationPreferences = {"email": False, "sms": False, "whatsapp": False}
        return self

class CampaignCreate(BaseModel):
    title: str = Field(..., min_length=3)
    channel: str = Field(..., min_length=2)
    targetAudience: Optional[str] = "All Branches"
    status: Optional[str] = "Active"
    budget: float = Field(0.0, ge=0.0)
    spend: Optional[float] = 0.0
    startDate: Optional[str] = None
    endDate: Optional[str] = None
    branchId: Optional[int] = None

class CampaignUpdate(BaseModel):
    title: Optional[str] = None
    channel: Optional[str] = None
    targetAudience: Optional[str] = None
    status: Optional[str] = None
    budget: Optional[float] = None
    spend: Optional[float] = None
    leadsCount: Optional[int] = None
    conversionsCount: Optional[int] = None
    revenueGenerated: Optional[float] = None
    startDate: Optional[str] = None
    endDate: Optional[str] = None

class LeadCreate(BaseModel):
    campaignId: Optional[int] = None
    customerId: Optional[int] = None
    leadName: str = Field(..., min_length=2)
    email: Optional[str] = None
    phone: Optional[str] = None
    sourceChannel: Optional[str] = "Meta Ads"
    notes: Optional[str] = None
    branchId: Optional[int] = None

class LeadUpdate(BaseModel):
    status: Optional[str] = None
    notes: Optional[str] = None
    assignedStaffId: Optional[int] = None

class NotificationCreate(BaseModel):
    title: str = Field(..., min_length=3)
    message: str = Field(..., min_length=5)
    category: Optional[str] = "System"
    priority: Optional[str] = "Info"
    targetRole: Optional[str] = "All"
    actionRoute: Optional[str] = None
    branchId: Optional[int] = None
    franchiseId: Optional[int] = None

class FeedbackCreate(BaseModel):
    customerId: Optional[int] = None
    customerName: str = Field(..., min_length=2)
    bookingId: Optional[int] = None
    tourPackage: str = Field(..., min_length=3)
    rating: int = Field(..., ge=1, le=5)
    npsScore: Optional[int] = Field(8, ge=0, le=10)
    sentiment: Optional[str] = "Positive"
    comment: Optional[str] = None
    branchId: Optional[int] = None

class FeedbackRespond(BaseModel):
    officialResponse: str = Field(..., min_length=2)

class AgentReengagementRequest(BaseModel):
    customerId: int
    discountPercentage: Optional[int] = 12
    customMessage: Optional[str] = None

class AgentCampaignCopyRequest(BaseModel):
    destination: str
    targetAudience: str
    season: Optional[str] = "Winter"
    discountCode: Optional[str] = "TRAVELSPHERE15"

class AgentThankYouRequest(BaseModel):
    bookingId: Optional[Union[int, str]] = Field(None, description="Booking ID (numeric) or public Booking Reference (e.g. 'TS-BK-2026-948')")
    bookingReference: Optional[str] = Field(None, description="Public Booking Reference (e.g. 'TS-BK-2026-948')")

    @model_validator(mode="after")
    def check_identifier(self):
        val = self.bookingReference or self.bookingId
        if val is None or (isinstance(val, str) and not val.strip()):
            raise ValueError("Either bookingId or bookingReference must be provided.")
        if isinstance(val, int) and val <= 0:
            raise ValueError("bookingId must be a positive integer if provided as numeric.")
        return self

class AgentReminderRequest(BaseModel):
    bookingId: Optional[Union[int, str]] = Field(None, description="Booking ID (numeric) or public Booking Reference (e.g. 'TS-BK-2026-948')")
    bookingReference: Optional[str] = Field(None, description="Public Booking Reference (e.g. 'TS-BK-2026-948')")
    reminderType: str = Field(..., min_length=3, description="'DESTINATION_10D' or 'PRE_DEPARTURE_3D'")

    @model_validator(mode="after")
    def check_identifier(self):
        val = self.bookingReference or self.bookingId
        if val is None or (isinstance(val, str) and not val.strip()):
            raise ValueError("Either bookingId or bookingReference must be provided.")
        if isinstance(val, int) and val <= 0:
            raise ValueError("bookingId must be a positive integer if provided as numeric.")
        return self

# ==============================================================================
# ==============================================================================
# OFFERS AND PROMOTIONS SCHEMAS
# ==============================================================================

class OfferCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=150)
    description: Optional[str] = Field(None, max_length=1000)
    discountType: str = Field(..., description="'PERCENTAGE' or 'FIXED'")
    discountValue: float = Field(..., gt=0)
    minBookingAmount: Optional[float] = Field(0.0, ge=0.0)
    maxDiscountAmount: Optional[float] = Field(None, gt=0.0)
    startDate: str
    endDate: str
    status: Optional[str] = "ACTIVE"
    branchId: Optional[int] = None
    applicablePackages: Optional[List[str]] = Field(default_factory=list)

    @field_validator("discountType")
    @classmethod
    def validate_discount_type(cls, v: str) -> str:
        clean = v.strip().upper()
        if clean not in ["PERCENTAGE", "FIXED"]:
            raise ValueError("discountType must be either 'PERCENTAGE' or 'FIXED'.")
        return clean

    @field_validator("discountValue")
    @classmethod
    def validate_discount_value(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("discountValue must be strictly positive.")
        return v

    @model_validator(mode="after")
    def validate_offer_rules(self):
        if self.discountType == "PERCENTAGE" and self.discountValue > 100:
            raise ValueError("Percentage discount value cannot exceed 100%.")
        if self.startDate and self.endDate and self.endDate < self.startDate:
            raise ValueError("End date must not precede start date.")
        return self

class OfferUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=3, max_length=150)
    description: Optional[str] = Field(None, max_length=1000)
    discountType: Optional[str] = None
    discountValue: Optional[float] = None
    minBookingAmount: Optional[float] = None
    maxDiscountAmount: Optional[float] = None
    startDate: Optional[str] = None
    endDate: Optional[str] = None
    status: Optional[str] = None
    branchId: Optional[int] = None
    applicablePackages: Optional[List[str]] = None

    @model_validator(mode="after")
    def validate_update_rules(self):
        if self.discountType:
            clean = self.discountType.strip().upper()
            if clean not in ["PERCENTAGE", "FIXED"]:
                raise ValueError("discountType must be either 'PERCENTAGE' or 'FIXED'.")
            self.discountType = clean
        if self.discountValue is not None and self.discountValue <= 0:
            raise ValueError("discountValue must be strictly positive.")
        if self.discountType == "PERCENTAGE" and self.discountValue is not None and self.discountValue > 100:
            raise ValueError("Percentage discount value cannot exceed 100%.")
        if self.startDate and self.endDate and self.endDate < self.startDate:
            raise ValueError("End date must not precede start date.")
        return self

class OfferValidateRequest(BaseModel):
    offerId: Optional[int] = None
    title: Optional[str] = None
    packageName: str = Field(..., min_length=2)
    bookingAmount: float = Field(..., gt=0)
    travelDate: Optional[str] = None
    branchId: Optional[int] = None
    franchiseId: Optional[int] = None

class OfferValidateResponse(BaseModel):
    valid: bool
    offerId: Optional[int] = None
    title: Optional[str] = None
    discountType: Optional[str] = None
    discountValue: Optional[float] = None
    calculatedDiscount: float = 0.0
    finalAmount: float = 0.0
    reason: Optional[str] = None

# ==============================================================================
# BOOKING CREATION & UPDATE SCHEMAS
# ==============================================================================

def _validate_image_url(value: Optional[str]) -> Optional[str]:
    if value is None or not value.strip():
        return None
    clean = value.strip()
    try:
        parsed = urlparse(clean)
    except ValueError as exc:
        raise ValueError("Package image URLs must be valid HTTPS URLs.") from exc
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("Package image URLs must use HTTPS.")
    return clean


def _normalize_package_code(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    clean = value.strip()
    return clean or None


class PackageCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    code: Optional[str] = None
    destination: str = Field(..., min_length=2, max_length=150)
    category: Optional[str] = "General"
    description: Optional[str] = None
    duration: Optional[str] = "5 Days / 4 Nights"
    numberOfDays: Optional[int] = Field(None, ge=1)
    price: float = Field(..., ge=0)
    totalSlots: int = Field(..., gt=0)
    bookedSlots: Optional[int] = Field(0, ge=0)
    status: Optional[str] = "Active"
    nextDeparture: Optional[str] = None
    image: Optional[str] = None
    galleryImages: Optional[List[str]] = None
    highlights: Optional[List[str]] = None
    inclusions: Optional[List[str]] = None
    exclusions: Optional[List[str]] = None
    termsConditions: Optional[str] = None
    cancellationPolicy: Optional[str] = None
    accommodationCategory: Optional[str] = None
    mealPlan: Optional[str] = None
    transportationDetails: Optional[str] = None
    minimumGroupSize: int = Field(1, ge=1)
    maximumGroupSize: int = Field(100, ge=1)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: Optional[str]) -> Optional[str]:
        return _normalize_package_code(value)

    @field_validator("image")
    @classmethod
    def validate_image(cls, value: Optional[str]) -> Optional[str]:
        return _validate_image_url(value)

    @field_validator("galleryImages")
    @classmethod
    def validate_gallery_images(cls, values: Optional[List[str]]) -> Optional[List[str]]:
        if values is None:
            return None
        if len(values) > 12:
            raise ValueError("A package can have at most 12 gallery images.")
        return [_validate_image_url(value) for value in values if value and value.strip()]

    @model_validator(mode="after")
    def validate_group_size(self):
        if self.minimumGroupSize > self.maximumGroupSize:
            raise ValueError("Minimum group size cannot exceed maximum group size.")
        return self

class PackageUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=150)
    code: Optional[str] = None
    destination: Optional[str] = Field(None, min_length=2, max_length=150)
    category: Optional[str] = None
    description: Optional[str] = None
    duration: Optional[str] = None
    numberOfDays: Optional[int] = Field(None, ge=1)
    price: Optional[float] = Field(None, ge=0)
    totalSlots: Optional[int] = Field(None, ge=0)
    status: Optional[str] = None
    nextDeparture: Optional[str] = None
    image: Optional[str] = None
    galleryImages: Optional[List[str]] = None
    highlights: Optional[List[str]] = None
    inclusions: Optional[List[str]] = None
    exclusions: Optional[List[str]] = None
    termsConditions: Optional[str] = None
    cancellationPolicy: Optional[str] = None
    accommodationCategory: Optional[str] = None
    mealPlan: Optional[str] = None
    transportationDetails: Optional[str] = None
    minimumGroupSize: Optional[int] = Field(None, ge=1)
    maximumGroupSize: Optional[int] = Field(None, ge=1)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: Optional[str]) -> Optional[str]:
        return _normalize_package_code(value)

    @field_validator("image")
    @classmethod
    def validate_image(cls, value: Optional[str]) -> Optional[str]:
        return _validate_image_url(value)

    @field_validator("galleryImages")
    @classmethod
    def validate_gallery_images(cls, values: Optional[List[str]]) -> Optional[List[str]]:
        if values is None:
            return None
        if len(values) > 12:
            raise ValueError("A package can have at most 12 gallery images.")
        return [_validate_image_url(value) for value in values if value and value.strip()]

class PartnerCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    category: str = Field(..., min_length=2, max_length=100)
    location: Optional[str] = None
    contactPerson: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    commissionRate: Optional[float] = Field(0, ge=0, le=100)
    commissionLabel: Optional[str] = None
    contractStatus: Optional[str] = "Active"
    contractExpiry: Optional[str] = None
    rating: Optional[float] = Field(0, ge=0, le=5)
    tripsHandled: Optional[int] = Field(0, ge=0)
    branchId: Optional[int] = None
    franchiseId: Optional[int] = None

    @field_validator("email")
    @classmethod
    def validate_partner_email(cls, v: Optional[str]):
        if v is None or not v.strip():
            return None
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", v.strip()):
            raise ValueError("Invalid partner email format.")
        return v.strip().lower()

class PartnerUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=150)
    category: Optional[str] = Field(None, min_length=2, max_length=100)
    location: Optional[str] = None
    contactPerson: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    commissionRate: Optional[float] = Field(None, ge=0, le=100)
    commissionLabel: Optional[str] = None
    contractStatus: Optional[str] = None
    contractExpiry: Optional[str] = None
    rating: Optional[float] = Field(None, ge=0, le=5)
    tripsHandled: Optional[int] = Field(None, ge=0)
    isActive: Optional[bool] = None

class ItineraryDayCreate(BaseModel):
    dayNumber: int = Field(..., ge=1)
    dayTitle: Optional[str] = None
    destination: Optional[str] = None
    activities: Optional[str] = None
    sightseeing: Optional[str] = None
    breakfast: Optional[str] = None
    lunch: Optional[str] = None
    dinner: Optional[str] = None
    accommodation: Optional[str] = None
    additionalNotes: Optional[str] = None
    departureTime: Optional[str] = None
    departureLocation: Optional[str] = None
    arrivalLocation: Optional[str] = None
    transport: Optional[str] = None
    guideContact: Optional[str] = None
    emergencyContact: Optional[str] = None

class ItineraryCreate(BaseModel):
    packageId: str
    title: str = Field(..., min_length=2, max_length=150)
    description: Optional[str] = None
    numberOfDays: int = Field(..., ge=1)
    days: Optional[List[ItineraryDayCreate]] = None

class ItineraryUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=2, max_length=150)
    description: Optional[str] = None
    numberOfDays: Optional[int] = Field(None, ge=1)

class BookingCreate(BaseModel):
    customerId: int
    customerName: Optional[str] = None
    packageName: str = Field(..., min_length=2, max_length=150)
    packageId: Optional[str] = None
    travelDate: str = Field(..., description="YYYY-MM-DD")
    pax: int = Field(..., ge=1, le=100)
    amount: Optional[float] = Field(None, ge=0)
    paymentStatus: Optional[str] = "Pending"
    specialRequests: Optional[str] = None
    branchId: Optional[int] = None
    franchiseId: Optional[int] = None
    assignedStaffId: Optional[int] = None
    status: Optional[str] = "Confirmed"

    @field_validator("travelDate")
    @classmethod
    def validate_travel_date_format(cls, v: str) -> str:
        clean = v.strip()
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", clean):
            raise ValueError("travelDate must be formatted as YYYY-MM-DD.")
        return clean

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> str:
        if not v:
            return "Confirmed"
        clean = v.strip().title()
        allowed = ["Confirmed", "Pending", "Completed", "Cancelled"]
        if clean not in allowed:
            raise ValueError(f"Status must be one of: {', '.join(allowed)}")
        return clean

class BookingUpdate(BaseModel):
    customerName: Optional[str] = None
    packageName: Optional[str] = None
    packageId: Optional[str] = None
    travelDate: Optional[str] = None
    pax: Optional[int] = Field(None, ge=1, le=100)
    amount: Optional[float] = Field(None, gt=0)
    branchId: Optional[int] = None
    franchiseId: Optional[int] = None
    assignedStaffId: Optional[int] = None
    status: Optional[str] = None
    paymentStatus: Optional[str] = None
    specialRequests: Optional[str] = None

    @field_validator("travelDate")
    @classmethod
    def validate_travel_date_format(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        clean = v.strip()
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", clean):
            raise ValueError("travelDate must be formatted as YYYY-MM-DD.")
        return clean

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        clean = v.strip().title()
        allowed = ["Confirmed", "Pending", "Completed", "Cancelled"]
        if clean not in allowed:
            raise ValueError(f"Status must be one of: {', '.join(allowed)}")
        return clean

class RefundRequest(BaseModel):
    """
    Records an actual refund against a booking. A refund is only marked as
    processed once this endpoint succeeds; the manual "Refunded" payment
    status is no longer accepted on booking create/update.
    """
    amount: Optional[float] = Field(None, gt=0)
    reference: Optional[str] = Field(None, max_length=120)
    method: Optional[str] = Field(None, max_length=60)
    reason: Optional[str] = Field(None, max_length=500)

# ==============================================================================
# WORKFORCE & TASK SCHEMAS
# ==============================================================================

class TaskCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=150)
    description: Optional[str] = Field(None, max_length=1000)
    assignedTo: int = Field(..., description="Target user ID to whom task is assigned")
    dueDate: str = Field(..., description="YYYY-MM-DD")
    priority: Optional[str] = "Medium"
    status: Optional[str] = "Pending"
    branchId: Optional[int] = None
    franchiseId: Optional[int] = None

    @field_validator("dueDate")
    @classmethod
    def validate_due_date_format(cls, v: str) -> str:
        clean = v.strip()
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", clean):
            raise ValueError("dueDate must be formatted as YYYY-MM-DD.")
        return clean

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v: Optional[str]) -> str:
        if not v:
            return "Medium"
        clean = v.strip().title()
        allowed = ["Low", "Medium", "High", "Critical"]
        if clean not in allowed:
            raise ValueError(f"Priority must be one of: {', '.join(allowed)}")
        return clean

    @field_validator("status")
    @classmethod
    def validate_task_status(cls, v: Optional[str]) -> str:
        if not v:
            return "Pending"
        clean = v.strip().title()
        allowed = ["Pending", "In Progress", "Completed", "Blocked"]
        if clean not in allowed:
            raise ValueError(f"Task status must be one of: {', '.join(allowed)}")
        return clean

class TaskUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=3, max_length=150)
    description: Optional[str] = Field(None, max_length=1000)
    assignedTo: Optional[int] = None
    dueDate: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None

    @field_validator("dueDate")
    @classmethod
    def validate_due_date_format(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        clean = v.strip()
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", clean):
            raise ValueError("dueDate must be formatted as YYYY-MM-DD.")
        return clean

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        clean = v.strip().title()
        allowed = ["Low", "Medium", "High", "Critical"]
        if clean not in allowed:
            raise ValueError(f"Priority must be one of: {', '.join(allowed)}")
        return clean

    @field_validator("status")
    @classmethod
    def validate_task_status(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        clean = v.strip().title()
        allowed = ["Pending", "In Progress", "Completed", "Blocked"]
        if clean not in allowed:
            raise ValueError(f"Task status must be one of: {', '.join(allowed)}")
        return clean
    agent_source: Optional[Literal["AI_GENERATED", "RULE_BASED_FALLBACK"]] = None


# ==============================================================================
# MODULE 1 COMPLETE: OTP, INVITATION, PROFILE & ADMIN USER SCHEMAS
# ==============================================================================

def _validate_strong_password(v: str) -> str:
    if len(v) < 8 or not (re.search(r"[a-z]", v) and re.search(r"[A-Z]", v) and re.search(r"\d", v)):
        raise ValueError("Password must be at least 8 characters and contain uppercase, lowercase, and numeric characters.")
    return v


def _clean_email(v: str) -> str:
    clean = v.strip().lower()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", clean):
        raise ValueError("Invalid email format")
    return clean


class OTPVerifyRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=150)
    otp: str = Field(..., min_length=6, max_length=6)
    purpose: Optional[Literal["REGISTRATION", "INVITATION"]] = "REGISTRATION"
    referenceId: Optional[str] = Field(None, max_length=60)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _clean_email(v)


class OTPResendRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=150)
    purpose: Optional[Literal["REGISTRATION", "INVITATION"]] = "REGISTRATION"
    referenceId: Optional[str] = Field(None, max_length=60)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _clean_email(v)


class ProfileUpdateRequest(BaseModel):
    model_config = {"extra": "forbid"}

    fullName: Optional[str] = Field(None, min_length=2, max_length=100)
    phone: Optional[str] = Field(None, min_length=7, max_length=20)
    title: Optional[str] = Field(None, min_length=2, max_length=100)
    city: Optional[str] = Field(None, min_length=2, max_length=100)


class AdminUserUpdateRequest(BaseModel):
    model_config = {"extra": "forbid"}

    fullName: Optional[str] = Field(None, min_length=2, max_length=100)
    phone: Optional[str] = Field(None, min_length=7, max_length=20)
    title: Optional[str] = Field(None, min_length=2, max_length=100)
    city: Optional[str] = Field(None, min_length=2, max_length=100)
    role: Optional[str] = Field(None, max_length=40)
    franchiseId: Optional[int] = Field(None, ge=1)
    branchId: Optional[int] = Field(None, ge=1)


class InvitationCreateRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=150)
    intendedRole: str = Field(..., max_length=40)
    franchiseId: Optional[int] = Field(None, ge=1)
    branchId: Optional[int] = Field(None, ge=1)
    notes: Optional[str] = Field(None, max_length=500)
    expiresInHours: Optional[int] = Field(None, ge=1, le=720)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _clean_email(v)


class InvitationTokenRequest(BaseModel):
    token: str = Field(..., min_length=10, max_length=200)


class InvitationVerifyOtpRequest(BaseModel):
    token: str = Field(..., min_length=10, max_length=200)
    otp: str = Field(..., min_length=6, max_length=6)


class InvitationAcceptRequest(BaseModel):
    model_config = {"extra": "forbid"}

    token: str = Field(..., min_length=10, max_length=200)
    fullName: str = Field(..., min_length=2, max_length=100)
    phone: str = Field(..., min_length=7, max_length=20)
    password: str = Field(..., min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str) -> str:
        return _validate_strong_password(v)

