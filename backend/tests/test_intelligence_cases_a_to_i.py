from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select

from app.database.session import get_session_factory
from app.models.intelligence import (
    FinancialEstimate,
    Keyword,
    KeywordCategory,
    OpportunityEvidence,
    OpportunityScore,
    UserFeedback,
)
from app.models.opportunity import Opportunity, OpportunityItem
from app.models.profile import UserProfile
from app.services.classification import KeywordMatcher, classify_opportunity
from app.services.intelligence import (
    analyze_opportunities,
    analyze_single_opportunity,
    recalculate_with_manual_finance,
    simulate_scenarios,
)


def _make_opp(
    db,
    *,
    code: str,
    title: str,
    description: str | None = None,
    mechanism: str = "compra_agil",
    call_number: int | None = 2,
    budget_clp: Decimal | None = None,
    payment_terms: str | None = "Pago a 30 días",
    region_code: int | None = 6,
    region_name: str | None = "O'Higgins",
    commune: str | None = "Rancagua",
    detail_fetched: bool = True,
    closing_days: int = 5,
    items: list[tuple[str, str | None, Decimal | None]] | None = None,
) -> Opportunity:
    now = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
    opp = Opportunity(
        source="mercado_publico",
        mechanism=mechanism,
        external_code=code,
        process_type="COT" if mechanism == "compra_agil" else "L1",
        title=title,
        description=description,
        status_code="publicada" if mechanism == "compra_agil" else "5",
        status_label="Publicada",
        call_number=call_number,
        buyer_name="Ilustre Municipalidad de Prueba",
        region_code=region_code,
        region_name=region_name,
        commune=commune,
        published_at=now,
        closing_at=now + timedelta(days=closing_days),
        currency="CLP",
        budget_amount=budget_clp,
        budget_amount_clp=budget_clp,
        budget_visible=budget_clp is not None,
        payment_terms_raw=payment_terms,
        official_url=f"https://buscador.mercadopublico.cl/ficha?code={code}",
        detail_fetched=detail_fetched,
    )
    for idx, (iname, idesc, qty) in enumerate(items or [], start=1):
        opp.items.append(
            OpportunityItem(
                correlative=idx,
                name=iname,
                description=idesc,
                quantity=qty,
            )
        )
    db.add(opp)
    db.flush()
    return opp


def test_case_a_remote_web_dev_capital_zero_green_and_single_retention(isolated_db):
    with get_session_factory()() as db:
        opp = _make_opp(
            db,
            code="CASE-A-001",
            title="Desarrollo de sitio web municipal y portal institucional",
            description=(
                "Servicio remoto de diseño y desarrollo web en WordPress. "
                "Se aceptan boletas de honorarios electrónicas. Sin entrega de materiales ni garantías."
            ),
            mechanism="compra_agil",
            call_number=2,
            budget_clp=Decimal("1500000.00"),
            commune="Rancagua",
        )
        db.commit()

        score = analyze_single_opportunity(db, opp)
        fin = db.scalar(select(FinancialEstimate).where(FinancialEstimate.opportunity_id == opp.id))
        assert fin is not None

        assert score.primary_category == "desarrollo_web"
        assert score.acquisition_type == "servicio"
        assert score.modality == "remoto"
        assert score.eligibility_status == "compatible"
        assert score.has_hard_blocker is False
        assert score.capital_status == "verde"
        assert score.capital_zero_eligible is True
        assert score.priority_tier in ("muy_alta", "alta")

        # Retención 2026 = 15.25%, descontada UNA sola vez y no en direct_costs_clp
        assert fin.tax_doc_type == "boleta_honorarios"
        assert fin.retention_rate_pct == Decimal("15.25")
        assert fin.gross_income_clp == Decimal("1500000.00")
        assert fin.retention_amount_clp == Decimal("228750.00")
        assert fin.net_cash_received_clp == Decimal("1271250.00")
        assert fin.direct_costs_clp == Decimal("0.00")
        assert fin.estimated_profit_clp == Decimal("1271250.00")


def test_case_b_notebooks_purchase_red_capital_and_blocked(isolated_db):
    with get_session_factory()() as db:
        opp = _make_opp(
            db,
            code="CASE-B-001",
            title="Compra de 20 notebooks para establecimiento educacional",
            description="Adquisición de 20 computadores portátiles con entrega inmediata y factura electrónica.",
            mechanism="licitacion",
            call_number=None,
            budget_clp=Decimal("15000000.00"),
            items=[("Notebook 15 pulgadas", "Laptop i5 16GB RAM", Decimal("20"))],
        )
        db.commit()

        score = analyze_single_opportunity(db, opp)
        fin = db.scalar(select(FinancialEstimate).where(FinancialEstimate.opportunity_id == opp.id))
        assert fin is not None

        assert score.primary_category == "equipamiento_comercializacion"
        assert score.acquisition_type == "producto"
        assert score.capital_status == "rojo"
        assert score.capital_zero_eligible is False
        assert score.has_hard_blocker is True
        assert score.eligibility_status in ("requiere_factura", "requiere_primera_categoria")
        assert score.priority_tier not in ("muy_alta", "alta")
        # Nunca convierte el costo desconocido de mercadería en $0
        assert fin.merchandise_cost_clp is None
        assert fin.estimated_profit_clp is None


def test_case_c_cameras_rancagua_missing_tools_not_green(isolated_db):
    with get_session_factory()() as db:
        opp = _make_opp(
            db,
            code="CASE-C-001",
            title="Instalación de cámaras de seguridad CCTV en Rancagua",
            description=(
                "Instalación de cámaras IP de videovigilancia en dependencias municipales de Rancagua. "
                "El comprador proporciona los materiales y equipos; el prestador debe contar con herramientas especializadas. "
                "Acepta boleta de honorarios."
            ),
            mechanism="compra_agil",
            call_number=2,
            budget_clp=Decimal("650000.00"),
            commune="Rancagua",
        )
        db.commit()

        score = analyze_single_opportunity(db, opp)
        assert score.primary_category == "camaras"
        assert score.acquisition_type == "servicio"
        assert score.modality == "presencial"
        assert score.eligibility_status == "requiere_herramientas"
        assert score.has_hard_blocker is False
        assert score.capital_status == "amarillo"
        assert score.capital_zero_eligible is False
        assert score.priority_tier not in ("muy_alta", "alta")


def test_case_d_compra_agil_first_call_requires_emt(isolated_db):
    with get_session_factory()() as db:
        opp = _make_opp(
            db,
            code="CASE-D-001",
            title="Desarrollo de software de gestión interna",
            description="Servicio remoto de desarrollo de software. Acepta boleta de honorarios.",
            mechanism="compra_agil",
            call_number=1,
            budget_clp=Decimal("1200000.00"),
        )
        db.commit()

        score = analyze_single_opportunity(db, opp)
        assert score.eligibility_status == "requiere_emt"
        assert score.has_hard_blocker is True
        assert score.priority_tier not in ("muy_alta", "alta")
        blockers = json.loads(score.blockers_json)
        assert any("EMT" in b for b in blockers)


def test_case_e_compra_agil_unknown_call_never_inferred(isolated_db):
    with get_session_factory()() as db:
        opp = _make_opp(
            db,
            code="CASE-E-001",
            title="Automatización de reportes e integración API",
            description="Servicio remoto de automatización de procesos en Python.",
            mechanism="compra_agil",
            call_number=None,
            budget_clp=Decimal("900000.00"),
        )
        db.commit()

        score = analyze_single_opportunity(db, opp)
        warnings = json.loads(score.warnings_json)
        assert "Llamado pendiente de verificación (1° EMT / 2° abierto)" in warnings
        assert "Falta confirmar aceptación de boleta de honorarios" in warnings
        assert score.eligibility_status == "requiere_revision"
        assert score.has_hard_blocker is False


def test_case_f_lexical_boundaries_negations_and_dedup(isolated_db):
    with get_session_factory()() as db:
        # Agregar keyword corta "ia" para probar frontera estricta
        cat_ia = db.scalar(select(KeywordCategory).where(KeywordCategory.slug == "automatizacion_ia"))
        assert cat_ia is not None
        db.add(
            Keyword(
                category_id=cat_ia.id,
                term="IA",
                normalized_term="ia",
                concept_group="ia_gen",
                match_mode="word",
                weight=1.4,
                is_active=True,
                is_system=False,
            )
        )
        db.commit()

        matcher = KeywordMatcher.from_db(db)

        # 1. "ia" NO debe coincidir dentro de "dia", "maquinaria", "comercial"
        fp = matcher.classify(
            "Día comercial de maquinaria agrícola",
            "Asistencia técnica comercial y secretaría durante el día.",
        )
        assert fp.categories == []
        assert fp.relevance_score == 0.0

        # 2. "ia" SÍ debe coincidir como palabra aislada
        tp = matcher.classify(
            "Implementación de IA para clasificación documental",
            "Uso de inteligencia artificial generativa y automatización.",
        )
        assert tp.primary_category == "automatizacion_ia"
        # "ia" y "inteligencia artificial generativa" comparten concept_group "ia_gen": deduplicado
        ia_match = tp.categories[0]
        assert ia_match.concept_groups.count("ia_gen") == 1

        # 3. Exclusiones contextuales sin anulación (programación cultural y redes sanitarias)
        cult = matcher.classify("Servicio de programación de actividades culturales 2026")
        assert cult.is_excluded is True
        assert cult.relevance_score == 0.0

        sanit = matcher.classify("Mantención de redes de agua potable y cámaras de inspección sanitaria")
        assert sanit.is_excluded is True
        assert sanit.relevance_score == 0.0

        # 4. Negaciones simples cercanas
        neg = matcher.classify(
            "Suministro de insumos de oficina",
            "No requiere software adicional; sin instalación ni capacitación.",
        )
        assert "desarrollo_software" not in neg.category_slugs
        assert "capacitacion" not in neg.category_slugs


def test_case_g_contextual_exclusion_overridden_by_strong_software(isolated_db):
    with get_session_factory()() as db:
        opp = _make_opp(
            db,
            code="CASE-G-001",
            title="Desarrollo de software para controlar la mantención de ascensores",
            description=(
                "Sistema informático web remoto para registro y trazabilidad de la mantención de ascensores. "
                "Acepta boleta de honorarios."
            ),
            mechanism="compra_agil",
            call_number=2,
            budget_clp=Decimal("1800000.00"),
        )
        db.commit()

        score = analyze_single_opportunity(db, opp)
        assert score.priority_tier != "irrelevante"
        assert score.primary_category == "desarrollo_software"
        assert score.relevance_score > 50.0
        assert score.capital_status == "verde"

        evidences = db.scalars(
            select(OpportunityEvidence).where(OpportunityEvidence.opportunity_id == opp.id)
        ).all()
        assert any(ev.rule_code.startswith("exclusion_overridden:") for ev in evidences)


def test_case_h_unknown_budget_and_payment_terms_stay_none_and_amber(isolated_db):
    with get_session_factory()() as db:
        opp = _make_opp(
            db,
            code="CASE-H-001",
            title="Servicio remoto de automatización de procesos con n8n",
            description="Automatización de flujos y generación automática de informes. Acepta boleta de honorarios.",
            mechanism="compra_agil",
            call_number=2,
            budget_clp=None,
            payment_terms=None,
        )
        db.commit()

        score = analyze_single_opportunity(db, opp)
        fin = db.scalar(select(FinancialEstimate).where(FinancialEstimate.opportunity_id == opp.id))
        assert fin is not None

        assert score.primary_category == "automatizacion_ia"
        assert score.capital_status == "amarillo"
        assert score.capital_zero_eligible is False
        assert score.estimated_profit_min_clp is None
        assert score.estimated_profit_likely_clp is None
        assert score.estimated_profit_max_clp is None
        assert fin.estimated_profit_clp is None
        assert fin.is_incomplete is True


def test_case_i_mixed_screen_install_training_component_breakdown(isolated_db):
    with get_session_factory()() as db:
        opp_with_budget = _make_opp(
            db,
            code="CASE-I-001",
            title="Provisión e instalación de pantalla interactiva y capacitación docente",
            description="Adquisición de pantalla interactiva 75 pulgadas con instalación en sala y taller docente.",
            mechanism="licitacion",
            call_number=None,
            budget_clp=Decimal("3500000.00"),
        )
        opp_no_budget = _make_opp(
            db,
            code="CASE-I-002",
            title="Provisión e instalación de pantalla interactiva y capacitación",
            description="Suministro de pantalla táctil educativa con instalación y capacitación.",
            mechanism="licitacion",
            call_number=None,
            budget_clp=None,
        )
        db.commit()

        s1 = analyze_single_opportunity(db, opp_with_budget)
        f1 = db.scalar(select(FinancialEstimate).where(FinancialEstimate.opportunity_id == opp_with_budget.id))
        assert f1 is not None
        assert s1.acquisition_type == "mixto"
        assert s1.capital_zero_eligible is False
        assert s1.capital_status == "rojo"
        assert f1.merchandise_cost_clp is None
        assert f1.transport_cost_clp is None
        assert f1.estimated_profit_clp is None
        sc1 = json.loads(f1.scenarios_json)
        assert "components" in sc1
        assert "producto" in sc1["components"]
        assert "servicio" in sc1["components"]

        s2 = analyze_single_opportunity(db, opp_no_budget)
        f2 = db.scalar(select(FinancialEstimate).where(FinancialEstimate.opportunity_id == opp_no_budget.id))
        assert f2 is not None
        assert s2.acquisition_type == "mixto"
        assert s2.capital_status == "amarillo"
        assert s2.capital_zero_eligible is False


def test_manual_finance_recalculation_and_three_scenarios(isolated_db):
    with get_session_factory()() as db:
        opp = _make_opp(
            db,
            code="MANUAL-001",
            title="Soporte informático presencial en Rancagua",
            description="Mantención computacional preventiva en oficinas municipales. Acepta boleta de honorarios.",
            mechanism="compra_agil",
            call_number=2,
            budget_clp=Decimal("800000.00"),
            commune="Rancagua",
        )
        db.commit()

        # Inicialmente presencial tiene traslado desconocido -> amarillo
        s_init = analyze_single_opportunity(db, opp)
        assert s_init.capital_status == "amarillo"

        # Usuario ingresa costos manuales (traslado $0 o cubierto y 25 horas)
        manual = FinancialEstimate(
            opportunity_id=opp.id,
            is_manual_override=True,
            proposed_offer_clp=Decimal("800000.00"),
            transport_cost_clp=Decimal("0.00"),
            materials_cost_clp=Decimal("0.00"),
            estimated_hours=Decimal("25.00"),
            tax_doc_type="boleta_honorarios",
        )
        s_updated = recalculate_with_manual_finance(db, opp, manual)
        fin = db.scalar(select(FinancialEstimate).where(FinancialEstimate.opportunity_id == opp.id))
        assert fin is not None
        assert fin.is_manual_override is True
        assert fin.retention_amount_clp == Decimal("122000.00")
        assert fin.net_cash_received_clp == Decimal("678000.00")
        assert fin.estimated_profit_clp == Decimal("678000.00")
        assert fin.effective_hourly_income_clp == Decimal("27120.00")
        assert s_updated.capital_status == "verde"
        assert s_updated.capital_zero_eligible is True

        scenarios = json.loads(fin.scenarios_json)
        assert set(scenarios.keys()) >= {"conservador", "probable", "optimista"}
        assert Decimal(scenarios["conservador"]["profit_clp"]) < Decimal(scenarios["probable"]["profit_clp"])
        assert Decimal(scenarios["probable"]["profit_clp"]) < Decimal(scenarios["optimista"]["profit_clp"])


def test_simulate_scenarios_and_feedback_recalibration(isolated_db):
    with get_session_factory()() as db:
        opp_a = _make_opp(
            db,
            code="SIM-A",
            title="Desarrollo de aplicación web remota",
            description="Desarrollo web en modalidad remota. Acepta boleta de honorarios.",
            mechanism="compra_agil",
            call_number=2,
            budget_clp=Decimal("1000000.00"),
        )
        opp_emt = _make_opp(
            db,
            code="SIM-EMT",
            title="Desarrollo de software API REST remoto",
            description="Servicio remoto de integración de API. Requiere factura electrónica.",
            mechanism="compra_agil",
            call_number=1,
            budget_clp=Decimal("1400000.00"),
        )
        db.commit()

        summary = analyze_opportunities(db)
        assert summary["analyzed"] == 2
        assert summary["relevant"] == 2
        assert summary["capital_zero"] == 2  # Ambos son servicios remotos sin costos previos ($0), aunque SIM-EMT tiene bloqueo EMT/factura

        # Verificar que simulate_scenarios NO muta el perfil ni los scores en BD
        profile_before = db.scalar(select(UserProfile).limit(1))
        assert profile_before is not None
        assert profile_before.has_emt_classification is False
        emt_score_before = db.get(OpportunityScore, opp_emt.id)
        assert emt_score_before is not None
        assert emt_score_before.eligibility_status == "requiere_emt"

        sims = simulate_scenarios(db)
        assert len(sims) == 3
        sim_a, sim_b, sim_c = sims
        assert sim_a["blocked_count"] == 1
        assert sim_b["blocked_count"] == 0
        assert sim_b["eligible_count"] >= sim_a["eligible_count"]
        assert sim_c["person_type"] == "persona_juridica"

        profile_after = db.scalar(select(UserProfile).limit(1))
        assert profile_after is not None
        assert profile_after.has_emt_classification is False
        assert profile_after.person_type == "persona_natural"

        # Probar recalibración acotada con UserFeedback
        db.add(UserFeedback(opportunity_id=opp_a.id, feedback_type="acertada"))
        db.add(UserFeedback(opportunity_id=opp_emt.id, feedback_type="incompatible"))
        db.add(UserFeedback(opportunity_id=opp_emt.id, feedback_type="incompatible"))
        db.commit()

        analyze_opportunities(db)
        recalibrated_a = db.get(OpportunityScore, opp_a.id)
        assert recalibrated_a is not None
        assert 0.0 <= recalibrated_a.total_score <= 100.0


def test_classification_performance_4012_opportunities_under_5_seconds(isolated_db):
    with get_session_factory()() as db:
        matcher = KeywordMatcher.from_db(db)

    sample_titles = [
        ("Desarrollo de sistema informático de gestión web", "Plataforma web remota en Python y PostgreSQL."),
        ("Compra de artículos de aseo y limpieza", "Cloro, detergente y escobillones para bodega."),
        ("Desarrollo de software para mantención de ascensores", "Sistema de control de mantención."),
        ("Instalación de cámaras de seguridad CCTV", "Videovigilancia en oficinas municipales."),
        ("Capacitación en Excel avanzado y Power BI", "Taller presencial de reportería y dashboards."),
        ("Adquisición de 15 notebooks i7", "Equipamiento computacional con entrega inmediata."),
    ]

    t0 = time.perf_counter()
    for i in range(4012):
        title, desc = sample_titles[i % len(sample_titles)]
        res = classify_opportunity(
            Opportunity(
                source="mercado_publico",
                mechanism="compra_agil",
                external_code=f"PERF-{i}",
                title=title,
                description=desc,
                status_code="publicada",
                official_url="https://example.local",
            ),
            matcher,
        )
        assert res is not None
    elapsed = time.perf_counter() - t0
    assert elapsed < 5.0, f"Clasificación de 4.012 oportunidades tardó {elapsed:.2f}s (límite < 5s)"
