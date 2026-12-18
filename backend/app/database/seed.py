from __future__ import annotations

import json
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.seed_keywords import seed_keywords
from app.models.profile import (
    AppSetting,
    GeographicPreference,
    TaxActivity,
    UserProfile,
    UserResource,
    UserSkill,
)

DEFAULT_SETTINGS: dict[str, tuple[object, str]] = {
    "daily_request_budget": (8000, "Límite diario conservador de peticiones API"),
    "manual_request_reserve": (500, "Consultas reservadas para acciones manuales del usuario"),
    "sync_compra_agil_minutes": (15, "Frecuencia sugerida para Compra Ágil (minutos)"),
    "sync_licitaciones_minutes": (30, "Frecuencia sugerida para Licitaciones activas (minutos)"),
    "honorarios_retention_rates": (
        {"2026": "15.25", "2027": "16.00", "2028": "17.00"},
        "Tasas legales de retención de boletas de honorarios por año calendario (%)",
    ),
    "score_weights": (
        {
            "technical_compatibility": 25,
            "financial_viability": 25,
            "admin_tax_compatibility": 20,
            "individual_execution": 10,
            "estimated_profitability": 10,
            "location_modality": 5,
            "remaining_time": 5,
        },
        "Ponderaciones iniciales editables del motor de puntuación (total 100)",
    ),
}


def seed_initial_data(db: Session) -> None:
    """Siembra idempotente del perfil comercial inicial y parámetros configurables."""
    existing_profile = db.scalar(select(UserProfile).limit(1))
    if existing_profile is None:
        profile = UserProfile(
            display_name="Perfil de demostración",
            profession="Consultoría de software",
            years_experience=5,
            region_code=6,
            region_name="O'Higgins",
            commune="Rancagua",
            employment_status="Simulación",
            available_capital_clp=Decimal("0.00"),
            merchandise_capital_clp=Decimal("0.00"),
            hourly_rate_target_clp=Decimal("25000.00"),
            weekly_available_hours=40,
            prefers_individual_execution=True,
            has_vehicle=True,
            person_type="persona_natural",
            tax_regime="segunda_categoria",
            can_issue_boleta_honorarios=True,
            can_issue_factura=False,
            has_first_category=False,
            has_emt_classification=False,
            is_mp_registered=True,
            is_mp_habil=True,
            mp_accreditation_valid_until=date(2027, 3, 31),
            mp_rubros_json=json.dumps(
                [
                    "Ingeniería en computación e informática",
                    "Programadores informáticos",
                ],
                ensure_ascii=False,
            ),
        )

        initial_skills = [
            ("Desarrollo de software", "software", "avanzado"),
            ("Programación informática", "software", "avanzado"),
            ("Desarrollo web", "web", "avanzado"),
            ("Integración de API REST", "software", "avanzado"),
            ("Automatización de procesos", "automatizacion", "avanzado"),
            ("Uso productivo de herramientas IA", "ia", "avanzado"),
            ("Soporte técnico informático", "soporte", "avanzado"),
            ("Reparación de computadores", "reparacion", "avanzado"),
            ("Diagnóstico de hardware", "reparacion", "avanzado"),
            ("Instalación de sistemas operativos", "soporte", "avanzado"),
            ("Configuración de equipos tecnológicos", "soporte", "avanzado"),
        ]
        for name, cat, level in initial_skills:
            profile.skills.append(
                UserSkill(name=name, category=cat, proficiency_level=level, is_verified=True, is_active=True)
            )

        initial_resources = [
            ("Vehículo propio", "vehiculo", True, "Disponible para traslados en O'Higgins y zonas cercanas"),
            ("Equipo de demostración", "hardware", True, "Estación principal de desarrollo e IA local"),
            ("Conexión a Internet estable", "conectividad", True, "Apta para trabajo y soporte remoto"),
        ]
        for name, rtype, avail, notes in initial_resources:
            profile.resources.append(
                UserResource(name=name, resource_type=rtype, is_available=avail, notes=notes)
            )

        initial_activities = [
            ("620100", "Actividades de programación informática", "segunda_categoria", True),
            ("854909", "Enseñanza de demostración", "segunda_categoria", True),
            ("620200", "Consultoría informática", "segunda_categoria", True),
        ]
        for code, name, cat, exempt in initial_activities:
            profile.tax_activities.append(
                TaxActivity(sii_code=code, name=name, tax_category=cat, vat_exempt=exempt, is_active=True)
            )

        geo_prefs = [
            (0, None, "Cobertura Nacional (Remoto)", None, "remoto"),
            (1, 6, "O'Higgins", "Rancagua", "presencial"),
            (1, 6, "O'Higgins", "Rengo", "presencial"),
            (1, 6, "O'Higgins", "Machalí", "presencial"),
            (1, 6, "O'Higgins", "Olivar", "presencial"),
            (2, 6, "O'Higgins", "Graneros", "presencial"),
            (2, 6, "O'Higgins", "Doñihue", "presencial"),
            (2, 6, "O'Higgins", "Malloa", "presencial"),
            (2, 6, "O'Higgins", "Quinta de Tilcoco", "presencial"),
            (2, 6, "O'Higgins", "Coinco", "presencial"),
            (2, 6, "O'Higgins", "San Vicente", "presencial"),
            (2, 6, "O'Higgins", "Mostazal", "presencial"),
            (2, 6, "O'Higgins", "Codegua", "presencial"),
            (2, 6, "O'Higgins", "San Fernando", "presencial"),
            (3, 6, "O'Higgins", None, "presencial"),
            (4, 13, "Metropolitana", None, "mixto"),
            (4, 7, "Maule", None, "mixto"),
        ]
        for zone, rcode, rname, commune, modality in geo_prefs:
            profile.geographic_preferences.append(
                GeographicPreference(
                    zone_priority=zone,
                    region_code=rcode,
                    region_name=rname,
                    commune=commune,
                    modality=modality,
                    is_active=True,
                )
            )

        db.add(profile)

    existing_keys = {row for row in db.scalars(select(AppSetting.key)).all()}
    for key, (val, desc) in DEFAULT_SETTINGS.items():
        if key not in existing_keys:
            db.add(
                AppSetting(
                    key=key,
                    value_json=json.dumps(val, ensure_ascii=False),
                    description=desc,
                )
            )

    db.commit()
    seed_keywords(db)
