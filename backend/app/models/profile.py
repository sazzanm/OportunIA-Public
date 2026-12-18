from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class UserProfile(Base):
    __tablename__ = "user_profile"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Perfil Principal")
    profession: Mapped[str] = mapped_column(String(150), nullable=False)
    years_experience: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    region_code: Mapped[int] = mapped_column(Integer, nullable=False, default=6)
    region_name: Mapped[str] = mapped_column(String(120), nullable=False, default="O'Higgins")
    commune: Mapped[str] = mapped_column(String(120), nullable=False, default="Rancagua")

    # Situación económica (sin hardcodear en lógica de negocio)
    employment_status: Mapped[str] = mapped_column(String(80), nullable=False, default="Disponible")
    available_capital_clp: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False, default=Decimal("0.00"))
    merchandise_capital_clp: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False, default=Decimal("0.00"))
    hourly_rate_target_clp: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False, default=Decimal("25000.00"))
    weekly_available_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=40)
    prefers_individual_execution: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    has_vehicle: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # Situación tributaria y Mercado Público
    person_type: Mapped[str] = mapped_column(String(50), nullable=False, default="persona_natural")
    tax_regime: Mapped[str] = mapped_column(String(50), nullable=False, default="segunda_categoria")
    can_issue_boleta_honorarios: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    can_issue_factura: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_first_category: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_emt_classification: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_mp_registered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_mp_habil: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    mp_accreditation_valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    mp_rubros_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    skills: Mapped[list[UserSkill]] = relationship(
        back_populates="profile", cascade="all, delete-orphan", lazy="selectin"
    )
    resources: Mapped[list[UserResource]] = relationship(
        back_populates="profile", cascade="all, delete-orphan", lazy="selectin"
    )
    tax_activities: Mapped[list[TaxActivity]] = relationship(
        back_populates="profile", cascade="all, delete-orphan", lazy="selectin"
    )
    geographic_preferences: Mapped[list[GeographicPreference]] = relationship(
        back_populates="profile", cascade="all, delete-orphan", lazy="selectin"
    )


class UserSkill(Base):
    __tablename__ = "user_skills"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("user_profile.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    proficiency_level: Mapped[str] = mapped_column(String(40), nullable=False, default="avanzado")
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    profile: Mapped[UserProfile] = relationship(back_populates="skills")


class UserResource(Base):
    __tablename__ = "user_resources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("user_profile.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(60), nullable=False)  # hardware | herramienta | vehiculo | conectividad
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    profile: Mapped[UserProfile] = relationship(back_populates="resources")


class TaxActivity(Base):
    __tablename__ = "tax_activities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("user_profile.id", ondelete="CASCADE"), nullable=False, index=True)
    sii_code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    tax_category: Mapped[str] = mapped_column(String(40), nullable=False, default="segunda_categoria")
    vat_exempt: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    profile: Mapped[UserProfile] = relationship(back_populates="tax_activities")


class GeographicPreference(Base):
    __tablename__ = "geographic_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("user_profile.id", ondelete="CASCADE"), nullable=False, index=True)
    zone_priority: Mapped[int] = mapped_column(Integer, nullable=False)  # 1..4 o 0=nacional remoto
    region_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    region_name: Mapped[str] = mapped_column(String(120), nullable=False)
    commune: Mapped[str | None] = mapped_column(String(120), nullable=True)
    modality: Mapped[str] = mapped_column(String(40), nullable=False, default="presencial")  # presencial | remoto | mixto
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    profile: Mapped[UserProfile] = relationship(back_populates="geographic_preferences")


class AppSetting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
