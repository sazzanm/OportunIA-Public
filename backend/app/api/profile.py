from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.profile import (
    GeographicPreference,
    TaxActivity,
    UserProfile,
    UserResource,
    UserSkill,
)
from app.schemas.api import UserProfileOut, UserProfileUpdate
from app.schemas.hito2 import ScenarioSimulationOut

router = APIRouter(prefix="/profile", tags=["profile"])


def _to_profile_out(profile: UserProfile) -> UserProfileOut:
    try:
        rubros = json.loads(profile.mp_rubros_json or "[]")
        if not isinstance(rubros, list):
            rubros = []
    except ValueError:
        rubros = []

    return UserProfileOut(
        id=profile.id,
        display_name=profile.display_name,
        profession=profile.profession,
        years_experience=profile.years_experience,
        region_code=profile.region_code,
        region_name=profile.region_name,
        commune=profile.commune,
        employment_status=profile.employment_status,
        available_capital_clp=profile.available_capital_clp,
        merchandise_capital_clp=profile.merchandise_capital_clp,
        hourly_rate_target_clp=profile.hourly_rate_target_clp,
        weekly_available_hours=profile.weekly_available_hours,
        prefers_individual_execution=profile.prefers_individual_execution,
        has_vehicle=profile.has_vehicle,
        person_type=profile.person_type,
        tax_regime=profile.tax_regime,
        can_issue_boleta_honorarios=profile.can_issue_boleta_honorarios,
        can_issue_factura=profile.can_issue_factura,
        has_first_category=profile.has_first_category,
        has_emt_classification=profile.has_emt_classification,
        is_mp_registered=profile.is_mp_registered,
        is_mp_habil=profile.is_mp_habil,
        mp_accreditation_valid_until=profile.mp_accreditation_valid_until,
        mp_rubros=[str(r) for r in rubros],
        skills=profile.skills,
        resources=profile.resources,
        tax_activities=profile.tax_activities,
        geographic_preferences=profile.geographic_preferences,
    )


@router.get("", response_model=UserProfileOut)
def get_profile(db: Session = Depends(get_db)) -> UserProfileOut:
    profile = db.scalar(select(UserProfile).limit(1))
    if profile is None:
        raise HTTPException(status_code=404, detail="Perfil comercial no inicializado.")
    return _to_profile_out(profile)


@router.put("", response_model=UserProfileOut)
def update_profile(payload: UserProfileUpdate, db: Session = Depends(get_db)) -> UserProfileOut:
    profile = db.scalar(select(UserProfile).limit(1))
    if profile is None:
        raise HTTPException(status_code=404, detail="Perfil comercial no inicializado.")

    profile.display_name = payload.display_name
    profile.profession = payload.profession
    profile.years_experience = payload.years_experience
    profile.region_code = payload.region_code
    profile.region_name = payload.region_name
    profile.commune = payload.commune
    profile.employment_status = payload.employment_status
    profile.available_capital_clp = payload.available_capital_clp
    profile.merchandise_capital_clp = payload.merchandise_capital_clp
    profile.hourly_rate_target_clp = payload.hourly_rate_target_clp
    profile.weekly_available_hours = payload.weekly_available_hours
    profile.prefers_individual_execution = payload.prefers_individual_execution
    profile.has_vehicle = payload.has_vehicle
    profile.person_type = payload.person_type
    profile.tax_regime = payload.tax_regime
    profile.can_issue_boleta_honorarios = payload.can_issue_boleta_honorarios
    profile.can_issue_factura = payload.can_issue_factura
    profile.has_first_category = payload.has_first_category
    profile.has_emt_classification = payload.has_emt_classification
    profile.is_mp_registered = payload.is_mp_registered
    profile.is_mp_habil = payload.is_mp_habil
    profile.mp_accreditation_valid_until = payload.mp_accreditation_valid_until
    profile.mp_rubros_json = json.dumps(payload.mp_rubros, ensure_ascii=False)

    profile.skills.clear()
    for sk in payload.skills:
        profile.skills.append(
            UserSkill(
                name=sk.name,
                category=sk.category,
                proficiency_level=sk.proficiency_level,
                is_verified=sk.is_verified,
                is_active=sk.is_active,
                notes=sk.notes,
            )
        )

    profile.resources.clear()
    for res in payload.resources:
        profile.resources.append(
            UserResource(
                name=res.name,
                resource_type=res.resource_type,
                is_available=res.is_available,
                notes=res.notes,
            )
        )

    profile.tax_activities.clear()
    for act in payload.tax_activities:
        profile.tax_activities.append(
            TaxActivity(
                sii_code=act.sii_code,
                name=act.name,
                tax_category=act.tax_category,
                vat_exempt=act.vat_exempt,
                is_active=act.is_active,
            )
        )

    profile.geographic_preferences.clear()
    for geo in payload.geographic_preferences:
        profile.geographic_preferences.append(
            GeographicPreference(
                zone_priority=geo.zone_priority,
                region_code=geo.region_code,
                region_name=geo.region_name,
                commune=geo.commune,
                modality=geo.modality,
                is_active=geo.is_active,
            )
        )

    db.commit()
    db.refresh(profile)
    return _to_profile_out(profile)


@router.post("/simulate", response_model=list[ScenarioSimulationOut])
def simulate_profile_scenarios(db: Session = Depends(get_db)) -> list[ScenarioSimulationOut]:
    try:
        from app.services.intelligence.orchestrator import simulate_scenarios
    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="Simulador de escenarios aún no disponible.",
        ) from exc

    scenarios = simulate_scenarios(db)
    enriched: list[ScenarioSimulationOut] = []
    for item in scenarios:
        payload = {
            **item,
            "capital_clp": item.get("capital_clp", item.get("available_capital_clp", "0")),
            "has_emt": item.get("has_emt", item.get("has_emt_classification", False)),
            "compatible_count": item.get(
                "compatible_count",
                int(item.get("eligible_count", 0)) + int(item.get("revisar_count", 0)),
            ),
        }
        enriched.append(ScenarioSimulationOut.model_validate(payload))
    return enriched
