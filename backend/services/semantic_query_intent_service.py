from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Sequence, Set


_WHITESPACE_RE = re.compile(r"\s+")
_TOKEN_RE = re.compile(r"\w+", re.UNICODE)


def _normalize_text(value: str) -> str:
    lowered = str(value or "").casefold()
    normalized = unicodedata.normalize("NFD", lowered)
    without_accents = "".join(character for character in normalized if unicodedata.category(character) != "Mn")
    return _WHITESPACE_RE.sub(" ", without_accents).strip()


def _tokenize(value: str) -> List[str]:
    return [token.casefold() for token in _TOKEN_RE.findall(_normalize_text(value))]


def _contains_phrase(text: str, phrase: str) -> bool:
    normalized_phrase = _normalize_text(phrase)
    if not normalized_phrase:
        return False
    return normalized_phrase in text


ENTITY_GROUPS: Dict[str, Sequence[str]] = {
    "workers": [
        "worker",
        "workers",
        "labor",
        "labour",
        "employee",
        "employees",
        "trabajador",
        "trabajadores",
        "trabajadoras",
        "empleado",
        "empleados",
        "empleadas",
        "mano de obra",
    ],
    "platforms": [
        "platform",
        "platforms",
        "gig",
        "algorithmic management",
        "plataforma",
        "plataformas",
        "gestion algoritmica",
    ],
}


CONCEPT_GROUPS: Dict[str, Sequence[str]] = {
    "agency": [
        "agency",
        "autonomy",
        "control",
        "discretion",
        "decision power",
        "decision-making",
        "agencia",
        "autonomia",
        "control",
        "discrecion",
        "capacidad de decision",
    ],
}


RELATION_DEFINITIONS: Dict[str, Dict[str, Sequence[str]]] = {
    "loss_or_reduction": {
        "triggers": [
            "lose",
            "losing",
            "loss",
            "lost",
            "reduced",
            "reducing",
            "reduction",
            "undermined",
            "undermining",
            "eroded",
            "erosion",
            "perder",
            "perdiendo",
            "perdida",
            "reduccion",
            "reducida",
            "reducido",
            "merma",
            "erosion",
            "socava",
            "socavar",
        ],
        "required_cues": [
            "lose agency",
            "losing agency",
            "loss of agency",
            "loss of control",
            "reduced autonomy",
            "reduced discretion",
            "constrained autonomy",
            "lack of control",
            "undermined control",
            "undermined autonomy",
            "deskilling",
            "algorithmic control",
            "surveillance",
            "unable to decide",
            "dependency",
            "perdida de agencia",
            "perdida de control",
            "reduccion de autonomia",
            "falta de control",
            "control algoritmico",
            "vigilancia",
            "descualificacion",
            "dependencia",
            "sin autonomia",
        ],
        "opposite_relation": "gain_or_recovery",
    },
    "gain_or_recovery": {
        "triggers": [
            "regain",
            "regaining",
            "recover",
            "recovery",
            "recovering",
            "gain agency",
            "gaining agency",
            "empowerment",
            "recuperar",
            "recuperando",
            "recuperacion",
            "ganar agencia",
            "empoderamiento",
        ],
        "required_cues": [
            "regain agency",
            "recover agency",
            "exercise agency",
            "worker resistance",
            "mutual support",
            "counter-narratives",
            "resourcefulness",
            "debrouille",
            "empowerment",
            "recuperar agencia",
            "ejercer agencia",
            "resistencia",
            "apoyo mutuo",
            "contranarrativas",
            "ingenio",
            "empoderamiento",
        ],
        "opposite_relation": "loss_or_reduction",
    },
    "constraint_or_control": {
        "triggers": [
            "constraint",
            "constraints",
            "control",
            "controlled",
            "restriction",
            "restricted",
            "restricting",
            "surveillance",
            "algorithmic management",
            "constraint or control",
            "restriccion",
            "restricciones",
            "control",
            "controlado",
            "vigilancia",
            "gestion algoritmica",
        ],
        "required_cues": [
            "algorithmic control",
            "algorithmic management",
            "surveillance",
            "restricted discretion",
            "limited autonomy",
            "managerial control",
            "control algoritmico",
            "gestion algoritmica",
            "vigilancia",
            "autonomia limitada",
            "discrecion restringida",
        ],
        "opposite_relation": "resistance_or_contestation",
    },
    "resistance_or_contestation": {
        "triggers": [
            "resistance",
            "contestation",
            "pushback",
            "organizing",
            "collective action",
            "resistencia",
            "contestacion",
            "organizacion",
            "accion colectiva",
        ],
        "required_cues": [
            "worker resistance",
            "collective action",
            "mutual support",
            "counter-narratives",
            "resourcefulness",
            "resistencia",
            "apoyo mutuo",
            "contranarrativas",
            "accion colectiva",
        ],
        "opposite_relation": "constraint_or_control",
    },
    "lack_or_absence": {
        "triggers": [
            "lack",
            "absence",
            "without",
            "missing",
            "falta",
            "ausencia",
            "sin",
            "carencia",
        ],
        "required_cues": [
            "lack of agency",
            "lack of control",
            "without autonomy",
            "missing discretion",
            "falta de agencia",
            "falta de control",
            "sin autonomia",
            "sin discrecion",
        ],
        "opposite_relation": "gain_or_recovery",
    },
}


OPPOSITE_CUE_OVERRIDES: Dict[str, Sequence[str]] = {
    "loss_or_reduction": [
        "regain agency",
        "recover agency",
        "exercise agency",
        "worker resistance",
        "mutual support",
        "counter-narratives",
        "resourcefulness",
        "debrouille",
        "empowerment",
        "recuperar agencia",
        "resistencia",
        "apoyo mutuo",
        "contranarrativas",
        "ingenio",
        "empoderamiento",
    ],
    "gain_or_recovery": [
        "loss of agency",
        "reduced autonomy",
        "lack of control",
        "algorithmic control",
        "surveillance",
        "deskilling",
        "perdida de agencia",
        "reduccion de autonomia",
        "falta de control",
        "control algoritmico",
        "vigilancia",
        "descualificacion",
    ],
    "constraint_or_control": [
        "worker resistance",
        "collective action",
        "mutual support",
        "resistencia",
        "accion colectiva",
        "apoyo mutuo",
    ],
    "resistance_or_contestation": [
        "algorithmic control",
        "surveillance",
        "restricted discretion",
        "control algoritmico",
        "vigilancia",
        "discrecion restringida",
    ],
    "lack_or_absence": [
        "exercise agency",
        "recover agency",
        "mutual support",
        "empowerment",
        "ejercer agencia",
        "recuperar agencia",
        "apoyo mutuo",
        "empoderamiento",
    ],
}


@dataclass(frozen=True)
class QueryIntent:
    entity_terms: List[str] = field(default_factory=list)
    concept_terms: List[str] = field(default_factory=list)
    relation_type: str = "neutral"
    required_cues: List[str] = field(default_factory=list)
    opposite_cues: List[str] = field(default_factory=list)
    anchor_terms: List[str] = field(default_factory=list)
    confidence: float = 0.0


class SemanticQueryIntentService:
    def extract_intent(self, query: str) -> QueryIntent:
        normalized_query = _normalize_text(query)
        query_tokens = set(_tokenize(normalized_query))
        relation_scores = self._score_relations(normalized_query)
        relation_type = "neutral"
        confidence = 0.0
        if relation_scores:
            relation_type, confidence = max(relation_scores.items(), key=lambda item: item[1])

        entity_terms = self._collect_matching_terms(normalized_query, query_tokens, ENTITY_GROUPS.values())
        concept_terms = self._collect_matching_terms(normalized_query, query_tokens, CONCEPT_GROUPS.values())
        required_cues = list(RELATION_DEFINITIONS.get(relation_type, {}).get("required_cues", []))
        opposite_cues = list(OPPOSITE_CUE_OVERRIDES.get(relation_type, []))
        anchor_terms = self._build_anchor_terms(entity_terms, concept_terms)

        return QueryIntent(
            entity_terms=entity_terms,
            concept_terms=concept_terms,
            relation_type=relation_type,
            required_cues=required_cues,
            opposite_cues=opposite_cues,
            anchor_terms=anchor_terms,
            confidence=confidence,
        )

    def _score_relations(self, normalized_query: str) -> Dict[str, float]:
        scores: Dict[str, float] = {}
        for relation_type, definition in RELATION_DEFINITIONS.items():
            hits = sum(1 for trigger in definition.get("triggers", []) if _contains_phrase(normalized_query, trigger))
            if hits <= 0:
                continue
            scores[relation_type] = min(1.0, 0.45 + 0.2 * hits)
        return scores

    def _collect_matching_terms(
        self,
        normalized_query: str,
        query_tokens: Set[str],
        term_groups: Iterable[Sequence[str]],
    ) -> List[str]:
        matches: List[str] = []
        seen: Set[str] = set()
        for terms in term_groups:
            for term in terms:
                normalized_term = _normalize_text(term)
                if not normalized_term or normalized_term in seen:
                    continue
                term_tokens = set(_tokenize(normalized_term))
                if _contains_phrase(normalized_query, normalized_term) or (term_tokens and term_tokens.issubset(query_tokens)):
                    seen.add(normalized_term)
                    matches.append(normalized_term)
        return matches

    def _build_anchor_terms(self, entity_terms: Sequence[str], concept_terms: Sequence[str]) -> List[str]:
        anchors = []
        seen: Set[str] = set()
        for term in list(entity_terms) + list(concept_terms):
            normalized_term = _normalize_text(term)
            if not normalized_term or normalized_term in seen:
                continue
            seen.add(normalized_term)
            anchors.append(normalized_term)
        return anchors


semantic_query_intent_service = SemanticQueryIntentService()
