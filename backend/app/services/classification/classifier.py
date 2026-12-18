from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database.seed_keywords import normalize_spanish
from app.models.intelligence import Keyword, KeywordCategory, KeywordExclusion
from app.models.opportunity import Opportunity

STRONG_OVERRIDE_CATEGORIES: frozenset[str] = frozenset(
    {
        "desarrollo_software",
        "desarrollo_web",
        "automatizacion_ia",
        "analisis_datos",
    }
)

_INVARIANT_PLURALS: frozenset[str] = frozenset(
    {
        "windows",
        "wordpress",
        "access",
        "macos",
        "linux",
        "analisis",
        "gratis",
        "campus",
        "virus",
        "antivirus",
        "status",
    }
)

# Negaciones simples en la misma cláusula antes o inmediatamente después de un término.
_PRE_NEGATION_RE = re.compile(
    r"(?:^|[.;:\n]|,\s*)\s*(?:[^.;:\n]{0,36}\b)?(?:"
    r"sin(?:\s+[a-z0-9]+\s+ni)?"
    r"|no\s+(?:requiere|se\s+requiere|incluye|contempla|considera|necesita|aplica|exige|corresponde|es)(?:\s+[a-z0-9]+\s+ni)?"
    r"|excluy(?:e|endo)"
    r"|excluid[oa]s?"
    r"|excepto"
    r")\b(?:\s+(?:de|el|la|los|las|un|una|ni))*\s*$"
)
_POST_NEGATION_RE = re.compile(
    r"^\s*(?::|\-)?\s*(?:no\s+aplica|no\s+requerid[oa]|no\s+incluid[oa]|excluido)\b"
)

# Señales de tipo de adquisición (servicio vs producto) y modalidad (remoto vs presencial).
_SERVICE_CUE_RE = re.compile(
    r"(?<![a-z0-9])(?:"
    r"servicios?\s+de|contratacion\s+de\s+servicio|prestacion\s+de\s+servicio|"
    r"desarrollo|programacion|implementacion|instalacion|mantencion|mantenimiento|"
    r"reparacion|diagnostico|soporte|capacitacion|taller(?:es)?|consultoria|asesoria|"
    r"automatizacion|configuracion|rediseno|actualizacion|migracion|integracion"
    r")(?![a-z0-9])"
)
_PRODUCT_CUE_RE = re.compile(
    r"(?<![a-z0-9])(?:"
    r"adquisicion\s+de|compra\s+de|suministro\s+de|provision\s+de|venta\s+de|"
    r"entrega\s+de\s+equipos|equipamiento|hardware|licencias?|insumos|repuestos|"
    r"unidades\s+de"
    r")(?![a-z0-9])"
)
_BUYER_PROVIDES_MATERIALS_RE = re.compile(
    r"(?<![a-z0-9])(?:"
    r"comprador\s+(?:proporciona|entrega|suministra|provee)\s+(?:los\s+)?materiales|"
    r"materiales\s+(?:proporcionados|entregados|suministrados)\s+por\s+(?:el\s+)?(?:comprador|organismo|mandante)|"
    r"sin\s+(?:suministro|compra)\s+de\s+(?:materiales|equipos|insumos)"
    r")(?![a-z0-9])"
)
_REMOTE_CUE_RE = re.compile(
    r"(?<![a-z0-9])(?:"
    r"remot[oa]s?|teletrabajo|a\s+distancia|online|en\s+linea|virtual|"
    r"no\s+presencial|soporte\s+remoto|e-?learning"
    r")(?![a-z0-9])"
)
_PRESENCIAL_CUE_RE = re.compile(
    r"(?<![a-z0-9])(?:"
    r"presencial(?:es)?|en\s+terreno|visita\s+(?:a\s+)?terreno|en\s+dependencias|"
    r"en\s+(?:el\s+)?establecimiento|en\s+oficinas|instalacion\s+en|"
    r"cableado\s+estructurado|punto(?:s)?\s+de\s+red"
    r")(?![a-z0-9])"
)
_HYBRID_CUE_RE = re.compile(
    r"(?<![a-z0-9])(?:modalidad\s+(?:mixta|hibrida)|mixt[oa]|hibrid[oa])(?![a-z0-9])"
)


@dataclass(frozen=True)
class EvidenceRecord:
    evidence_type: str  # keyword | exclusion | eligibility | finance
    source_field: str  # title | description | items | metadata
    snippet: str
    rule_code: str
    impact: str  # positive | warning | blocker | neutral


@dataclass(frozen=True)
class CategoryMatch:
    slug: str
    name: str
    score: float
    matched_terms: tuple[str, ...]
    concept_groups: tuple[str, ...]
    is_service_category: bool
    requires_merchandise: bool
    requires_special_tools: bool


@dataclass
class ClassificationResult:
    categories: list[CategoryMatch] = field(default_factory=list)
    category_slugs: list[str] = field(default_factory=list)
    category_names: list[str] = field(default_factory=list)
    primary_category: str | None = None
    relevance_score: float = 0.0
    acquisition_type: str = "desconocido"  # servicio | producto | mixto | desconocido
    modality: str = "desconocido"  # remoto | presencial | mixto | desconocido
    is_excluded: bool = False
    exclusion_reasons: list[str] = field(default_factory=list)
    matched_signals: list[str] = field(default_factory=list)
    buyer_provides_materials: bool = False
    evidence: list[EvidenceRecord] = field(default_factory=list)


@dataclass(frozen=True)
class _CompiledKeyword:
    category_slug: str
    term: str
    normalized_term: str
    concept_group: str
    match_mode: str
    weight: float
    pattern: re.Pattern[str]
    raw_pattern: str


@dataclass(frozen=True)
class _CompiledCategory:
    slug: str
    name: str
    default_weight: float
    is_service_category: bool
    requires_merchandise: bool
    requires_special_tools: bool
    display_order: int
    prefilter_pattern: re.Pattern[str]
    keywords: tuple[_CompiledKeyword, ...]


@dataclass(frozen=True)
class _CompiledExclusion:
    term: str
    normalized_term: str
    reason: str
    is_contextual: bool
    override_categories: frozenset[str]
    pattern: re.Pattern[str]
    raw_pattern: str


def _token_to_spanish_regex(token: str) -> str:
    if token == "red":
        return r"red(?:es)?"
    if not token.isalpha() or len(token) < 4 or token in _INVARIANT_PLURALS:
        return re.escape(token)

    if token.endswith("es") and len(token) >= 6 and token[-3] in "rnldjs":
        stem = re.escape(token[:-2])
        return f"{stem}(?:es)?"
    if token.endswith("s") and len(token) >= 5 and token[-2] in "aeiouktpbcg":
        stem = re.escape(token[:-1])
        return f"{stem}s?"
    if token[-1] in "aeiou":
        return f"{re.escape(token)}s?"
    if token[-1] == "z":
        return f"{re.escape(token[:-1])}(?:z|ces)"
    if token[-1] in "ktpbcgm":
        return f"{re.escape(token)}(?:e?s)?"
    return f"{re.escape(token)}(?:es|s)?"


def _build_term_pattern_str(normalized_term: str, match_mode: str) -> str:
    if match_mode == "partial":
        return re.escape(normalized_term)
    if match_mode == "exact":
        return rf"(?<![a-z0-9]){re.escape(normalized_term)}(?![a-z0-9])"

    tokens = normalized_term.split()
    if not tokens:
        return r"(?!x)x"
    parts = [_token_to_spanish_regex(tok) for tok in tokens]
    body = r"\s+".join(parts)
    return rf"(?<![a-z0-9]){body}(?![a-z0-9])"


def _extract_snippet(norm_text: str, start: int, end: int, radius: int = 45) -> str:
    left = max(0, start - radius)
    right = min(len(norm_text), end + radius)
    prefix = "..." if left > 0 else ""
    suffix = "..." if right < len(norm_text) else ""
    return f"{prefix}{norm_text[left:right].strip()}{suffix}"[:390]


def _is_negated_at(norm_text: str, start: int, end: int) -> bool:
    window_before = norm_text[max(0, start - 50) : start]
    if _PRE_NEGATION_RE.search(window_before):
        return True
    window_after = norm_text[end : min(len(norm_text), end + 28)]
    if _POST_NEGATION_RE.search(window_after):
        return True
    return False


class KeywordMatcher:
    """Motor precompilado de coincidencia léxica en español para clasificación rápida en lote."""

    def __init__(
        self,
        categories: Iterable[KeywordCategory],
        exclusions: Iterable[KeywordExclusion],
    ) -> None:
        compiled_cats: list[_CompiledCategory] = []
        for cat in sorted(categories, key=lambda c: (c.display_order, c.id)):
            if not cat.is_active:
                continue
            kw_list: list[_CompiledKeyword] = []
            # Ordenar términos más largos primero para priorizar coincidencias específicas
            sorted_kws = sorted(
                (k for k in cat.keywords if k.is_active and k.normalized_term),
                key=lambda k: len(k.normalized_term),
                reverse=True,
            )
            for kw in sorted_kws:
                raw_pat = _build_term_pattern_str(kw.normalized_term, kw.match_mode)
                kw_list.append(
                    _CompiledKeyword(
                        category_slug=cat.slug,
                        term=kw.term,
                        normalized_term=kw.normalized_term,
                        concept_group=kw.concept_group,
                        match_mode=kw.match_mode,
                        weight=float(kw.weight),
                        pattern=re.compile(raw_pat),
                        raw_pattern=raw_pat,
                    )
                )
            if not kw_list:
                continue
            combined_pat = "|".join(f"(?:{k.raw_pattern})" for k in kw_list)
            compiled_cats.append(
                _CompiledCategory(
                    slug=cat.slug,
                    name=cat.name,
                    default_weight=float(cat.default_weight),
                    is_service_category=bool(cat.is_service_category),
                    requires_merchandise=bool(cat.requires_merchandise),
                    requires_special_tools=bool(cat.requires_special_tools),
                    display_order=int(cat.display_order),
                    prefilter_pattern=re.compile(combined_pat),
                    keywords=tuple(kw_list),
                )
            )

        self.categories: tuple[_CompiledCategory, ...] = tuple(compiled_cats)

        compiled_excls: list[_CompiledExclusion] = []
        for ex in exclusions:
            if not ex.is_active or not ex.normalized_term:
                continue
            try:
                overrides_raw = json.loads(ex.override_categories_json or "[]")
                overrides = frozenset(str(x) for x in overrides_raw) if overrides_raw else STRONG_OVERRIDE_CATEGORIES
            except ValueError:
                overrides = STRONG_OVERRIDE_CATEGORIES
            raw_pat = _build_term_pattern_str(ex.normalized_term, "word")
            compiled_excls.append(
                _CompiledExclusion(
                    term=ex.term,
                    normalized_term=ex.normalized_term,
                    reason=ex.reason or f"Exclusión contextual: {ex.term}",
                    is_contextual=bool(ex.is_contextual),
                    override_categories=overrides,
                    pattern=re.compile(raw_pat),
                    raw_pattern=raw_pat,
                )
            )
        self.exclusions: tuple[_CompiledExclusion, ...] = tuple(compiled_excls)
        if compiled_excls:
            self._exclusion_prefilter: re.Pattern[str] | None = re.compile(
                "|".join(f"(?:{e.raw_pattern})" for e in compiled_excls)
            )
        else:
            self._exclusion_prefilter = None

    @classmethod
    def from_db(cls, db: Session) -> KeywordMatcher:
        categories = db.scalars(
            select(KeywordCategory)
            .where(KeywordCategory.is_active.is_(True))
            .options(selectinload(KeywordCategory.keywords))
            .order_by(KeywordCategory.display_order, KeywordCategory.id)
        ).all()
        exclusions = db.scalars(
            select(KeywordExclusion).where(KeywordExclusion.is_active.is_(True))
        ).all()
        return cls(categories, exclusions)

    def classify(
        self,
        title: str | None,
        description: str | None = None,
        items_text: str | None = None,
    ) -> ClassificationResult:
        fields: list[tuple[str, str]] = []
        norm_title = normalize_spanish(title or "")
        norm_desc = normalize_spanish(description or "")
        norm_items = normalize_spanish(items_text or "")

        if norm_title:
            fields.append(("title", norm_title))
        if norm_desc:
            fields.append(("description", norm_desc))
        if norm_items:
            fields.append(("items", norm_items))

        combined_text = " | ".join(text for _, text in fields)
        result = ClassificationResult()
        if not combined_text:
            return result

        result.buyer_provides_materials = bool(_BUYER_PROVIDES_MATERIALS_RE.search(combined_text))

        # 1. Evaluar categorías con pre-filtro rápido por categoría
        cat_matches: list[CategoryMatch] = []
        cat_spans: dict[str, list[tuple[str, int, int]]] = {}
        seen_evidence_keys: set[tuple[str, str, str]] = set()

        for cat in self.categories:
            if not cat.prefilter_pattern.search(combined_text):
                continue

            # Deduplicar señales por concept_group dentro de la categoría
            concept_best: dict[str, tuple[float, str]] = {}
            matched_terms_order: list[str] = []
            spans_for_cat: list[tuple[str, int, int]] = []

            for field_name, field_text in fields:
                if not cat.prefilter_pattern.search(field_text):
                    continue
                title_bonus = 0.25 if field_name == "title" else 0.0
                for kw in cat.keywords:
                    for m in kw.pattern.finditer(field_text):
                        if _is_negated_at(field_text, m.start(), m.end()):
                            ev_key = ("negation", field_name, kw.normalized_term)
                            if ev_key not in seen_evidence_keys:
                                seen_evidence_keys.add(ev_key)
                                result.evidence.append(
                                    EvidenceRecord(
                                        evidence_type="keyword",
                                        source_field=field_name,
                                        snippet=_extract_snippet(field_text, m.start(), m.end()),
                                        rule_code=f"negation_detected:{cat.slug}:{kw.concept_group}",
                                        impact="neutral",
                                    )
                                )
                            continue

                        spans_for_cat.append((field_name, m.start(), m.end()))
                        eff_weight = kw.weight + title_bonus
                        prev = concept_best.get(kw.concept_group)
                        if prev is None or eff_weight > prev[0]:
                            concept_best[kw.concept_group] = (eff_weight, kw.term)
                        if kw.term not in matched_terms_order:
                            matched_terms_order.append(kw.term)

                        ev_key = (cat.slug, kw.concept_group, field_name)
                        if ev_key not in seen_evidence_keys:
                            seen_evidence_keys.add(ev_key)
                            result.evidence.append(
                                EvidenceRecord(
                                    evidence_type="keyword",
                                    source_field=field_name,
                                    snippet=_extract_snippet(field_text, m.start(), m.end()),
                                    rule_code=f"kw:{cat.slug}:{kw.concept_group}",
                                    impact="positive",
                                )
                            )
                        break  # Basta la primera coincidencia no negada de este término en este campo

            if concept_best:
                raw_sum = sum(val[0] for val in concept_best.values())
                cat_score = round(raw_sum * cat.default_weight, 4)
                cat_spans[cat.slug] = spans_for_cat
                cat_matches.append(
                    CategoryMatch(
                        slug=cat.slug,
                        name=cat.name,
                        score=cat_score,
                        matched_terms=tuple(matched_terms_order),
                        concept_groups=tuple(concept_best.keys()),
                        is_service_category=cat.is_service_category,
                        requires_merchandise=cat.requires_merchandise,
                        requires_special_tools=cat.requires_special_tools,
                    )
                )

        cat_matches.sort(key=lambda c: c.score, reverse=True)
        matched_slugs = {c.slug for c in cat_matches}

        # 2. Evaluar exclusiones contextuales con anulación por categorías fuertes TI
        if self._exclusion_prefilter and self._exclusion_prefilter.search(combined_text):
            for ex in self.exclusions:
                matched_ex_field: str | None = None
                matched_ex_span: tuple[int, int] | None = None
                matched_ex_text = ""
                for field_name, field_text in fields:
                    m = ex.pattern.search(field_text)
                    if m and not _is_negated_at(field_text, m.start(), m.end()):
                        matched_ex_field = field_name
                        matched_ex_span = (m.start(), m.end())
                        matched_ex_text = field_text
                        break
                if matched_ex_field is None or matched_ex_span is None:
                    continue

                snippet = _extract_snippet(matched_ex_text, matched_ex_span[0], matched_ex_span[1])
                overridden_by: set[str] = set()
                if ex.is_contextual:
                    ex_start, ex_end = matched_ex_span
                    for slug in matched_slugs.intersection(ex.override_categories):
                        # Solo anula si la categoría fuerte tiene al menos un match disjunto de la exclusión
                        for sp_field, sp_start, sp_end in cat_spans.get(slug, []):
                            if sp_field != matched_ex_field or sp_end <= ex_start or sp_start >= ex_end:
                                overridden_by.add(slug)
                                break

                if ex.is_contextual and overridden_by:
                    result.evidence.append(
                        EvidenceRecord(
                            evidence_type="exclusion",
                            source_field=matched_ex_field,
                            snippet=f"Exclusión '{ex.term}' anulada por categoría fuerte ({', '.join(sorted(overridden_by))}): {snippet}"[:390],
                            rule_code=f"exclusion_overridden:{ex.normalized_term[:40]}",
                            impact="positive",
                        )
                    )
                else:
                    result.is_excluded = True
                    result.exclusion_reasons.append(ex.reason)
                    result.evidence.append(
                        EvidenceRecord(
                            evidence_type="exclusion",
                            source_field=matched_ex_field,
                            snippet=f"Excluida ({ex.term}): {snippet}"[:390],
                            rule_code=f"contextual_exclusion:{ex.normalized_term[:40]}",
                            impact="blocker",
                        )
                    )

        result.categories = cat_matches
        result.category_slugs = [c.slug for c in cat_matches]
        result.category_names = [c.name for c in cat_matches]
        result.matched_signals = [
            f"{c.name}: {', '.join(c.matched_terms[:4])}" for c in cat_matches
        ]

        if result.is_excluded or not cat_matches:
            result.primary_category = cat_matches[0].slug if (cat_matches and not result.is_excluded) else None
            result.relevance_score = 0.0
        else:
            result.primary_category = cat_matches[0].slug
            best = cat_matches[0].score
            secondary_bonus = sum(min(c.score * 0.25, 0.8) for c in cat_matches[1:3])
            # Escala suave a 0..100: un concepto fuerte (~1.9) da ~62, 2+ conceptos (~3.2) ~84, 3+ ~95-100
            raw_rel = (best + secondary_bonus) * 26.0 + 12.0
            result.relevance_score = round(min(100.0, max(0.0, raw_rel)), 2)

        result.acquisition_type = _infer_acquisition_type(combined_text, cat_matches, result.buyer_provides_materials)
        result.modality = _infer_modality(combined_text, cat_matches)
        return result


def _infer_acquisition_type(
    combined_text: str,
    cat_matches: list[CategoryMatch],
    buyer_provides_materials: bool,
) -> str:
    has_service_cat = any(c.is_service_category and not c.requires_merchandise for c in cat_matches)
    has_merch_cat = any(c.requires_merchandise for c in cat_matches)
    has_service_cue = bool(_SERVICE_CUE_RE.search(combined_text))
    has_product_cue = bool(_PRODUCT_CUE_RE.search(combined_text)) and not buyer_provides_materials

    # Si solo hay categorías de servicio (ej. redes/cámaras con comprador aporta materiales) sin categoría de mercadería
    if buyer_provides_materials and has_service_cat and not has_merch_cat:
        return "servicio"

    if has_merch_cat and (has_service_cat or has_service_cue):
        return "mixto"
    if has_service_cat and has_product_cue:
        return "mixto"
    if has_service_cue and has_product_cue:
        return "mixto"
    if has_merch_cat or has_product_cue:
        return "producto"
    if has_service_cat or has_service_cue:
        return "servicio"
    return "desconocido"


def _infer_modality(combined_text: str, cat_matches: list[CategoryMatch]) -> str:
    has_hybrid = bool(_HYBRID_CUE_RE.search(combined_text))
    has_remote = bool(_REMOTE_CUE_RE.search(combined_text))
    has_presencial = bool(_PRESENCIAL_CUE_RE.search(combined_text))

    if has_hybrid or (has_remote and has_presencial):
        return "mixto"
    if has_remote:
        return "remoto"
    if has_presencial:
        return "presencial"

    slugs = {c.slug for c in cat_matches}
    if slugs.intersection({"redes", "camaras", "tecnologia_educativa"}):
        return "presencial"
    return "desconocido"


def classify_opportunity(
    opp: Opportunity,
    matcher: KeywordMatcher,
) -> ClassificationResult:
    items_parts: list[str] = []
    for item in opp.items or []:
        part = " ".join(
            p for p in (item.name, item.description, item.category_name) if p
        )
        if part:
            items_parts.append(part)
    items_text = " | ".join(items_parts)
    return matcher.classify(opp.title, opp.description, items_text)
