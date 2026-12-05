"""Deterministic, field-aware filtering for unified job records."""

import re
from collections.abc import Iterable
from typing import Any


_TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:\+\+|#)?", re.IGNORECASE)
_SENTENCE_PATTERN = re.compile(r"[.!?;\n]+")
_GENERIC_MODIFIER_PATTERN = re.compile(
    r"\b(?:job|jobs|vacancy|vacancies|opportunity|opportunities)\b",
    re.IGNORECASE,
)
_HARD_REQUIRED_CUE_PATTERN = re.compile(
    r"\b(?:required|requirement|mandatory|essential|must(?:\s+have)?)\b",
    re.IGNORECASE,
)
_QUALIFICATION_CUE_PATTERN = re.compile(
    r"\b(?:experience|proficiency|expertise|knowledge|familiarity)\s+"
    r"(?:\w+\s+){0,2}(?:with|in|of|using)\b|"
    r"\b(?:proficient|skilled)\s+(?:in|with|at)\b|"
    r"\bhands[- ]on\s+(?:experience\s+)?(?:with|in|using)\b",
    re.IGNORECASE,
)
_OPTIONAL_CUE_PATTERN = re.compile(
    r"\b(?:optional|bonus|preferred|preferably|desirable|ideally)\b|"
    r"\bnice[- ]to[- ]have\b|\ba\s+plus\b|\bnot\s+required\b",
    re.IGNORECASE,
)
_ROLE_CATALOGUE_PATTERN = re.compile(
    r"\b(?:following|other)\s+(?:job\s+)?"
    r"(?:roles|positions|specializations|specialities|specialties)\b|"
    r"\bnot\s+your\s+tech\s+stack\b",
    re.IGNORECASE,
)
_LLM_IMPLEMENTATION_PATTERN = re.compile(
    r"\b(?:architect|design|build|implement|integrate|develop|deploy|"
    r"fine[- ]tune|train|serve)\b"
    r"(?:[\W_]+\w+){0,5}[\W_]+"
    r"(?:LLMs?|large\s+language\s+models?|GenAI|generative\s+AI)\b",
    re.IGNORECASE,
)

# Keep equivalences explicit and deliberately small. Each concept is a group
# of token sequences where any one sequence is sufficient evidence.
_SYNONYMS: dict[str, tuple[tuple[str, ...], ...]] = {
    "ai": (("ai",), ("artificial", "intelligence")),
    "artificial_intelligence": (("ai",), ("artificial", "intelligence")),
}


def normalize_search_query(query: str | None) -> str | None:
    """Remove generic job-search modifiers and return a provider-safe query.

    If no role or skill terms remain, return ``None`` so callers can perform
    an unfiltered retrieval rather than searching for a generic modifier.
    """
    if not isinstance(query, str) or not query.strip():
        return None

    cleaned = _GENERIC_MODIFIER_PATTERN.sub(" ", query)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" \t\r\n,;:|-/().!?[]{}\"")
    return cleaned or None


def _tokens(value: Any) -> list[str]:
    if not isinstance(value, str):
        return []
    return [match.group(0).casefold() for match in _TOKEN_PATTERN.finditer(value)]


def _contains_sequence(tokens: list[str], sequence: tuple[str, ...]) -> bool:
    width = len(sequence)
    return any(
        tuple(tokens[index:index + width]) == sequence
        for index in range(len(tokens) - width + 1)
    )


def _query_concepts(query: str) -> list[tuple[tuple[str, ...], ...]]:
    query_tokens = _tokens(query)
    concepts = []
    index = 0

    while index < len(query_tokens):
        if query_tokens[index:index + 2] == ["artificial", "intelligence"]:
            concepts.append(_SYNONYMS["artificial_intelligence"])
            index += 2
            continue

        token = query_tokens[index]
        concepts.append(_SYNONYMS.get(token, ((token,),)))
        index += 1

    return concepts


def _matched_concepts(
    concepts: list[tuple[tuple[str, ...], ...]],
    text: Any,
) -> set[int]:
    text_tokens = _tokens(text)
    return {
        index
        for index, alternatives in enumerate(concepts)
        if any(_contains_sequence(text_tokens, alternative) for alternative in alternatives)
    }


def _matched_skills(
    concepts: list[tuple[tuple[str, ...], ...]],
    skills: Any,
) -> set[int]:
    if isinstance(skills, str):
        skill_values: Iterable[Any] = (skills,)
    elif isinstance(skills, (list, tuple, set)):
        skill_values = skills
    else:
        skill_values = ()

    matches: set[int] = set()
    for skill in skill_values:
        matches.update(_matched_concepts(concepts, skill))
    return matches


def _description_required_matches(
    concepts: list[tuple[tuple[str, ...], ...]],
    description: Any,
) -> set[int]:
    """Match direct requirement evidence and explicit LLM implementation work."""
    if not isinstance(description, str):
        return set()

    matches: set[int] = set()
    for sentence in _SENTENCE_PATTERN.split(description):
        # Provider descriptions can append recruiter-wide catalogues of roles;
        # their contents do not describe the specific vacancy.
        if _ROLE_CATALOGUE_PATTERN.search(sentence):
            continue

        llm_implementation = bool(_LLM_IMPLEMENTATION_PATTERN.search(sentence))
        ai_concept_indices = {
            index
            for index, alternatives in enumerate(concepts)
            if alternatives == _SYNONYMS["ai"]
        }
        if llm_implementation:
            matches.update(ai_concept_indices)

        sentence_tokens = [match.group(0).casefold() for match in _TOKEN_PATTERN.finditer(sentence)]
        token_spans = list(_TOKEN_PATTERN.finditer(sentence))
        for index, alternatives in enumerate(concepts):
            for alternative in alternatives:
                width = len(alternative)
                for start in range(len(sentence_tokens) - width + 1):
                    if tuple(sentence_tokens[start:start + width]) != alternative:
                        continue
                    char_start = token_spans[start].start()
                    char_end = token_spans[start + width - 1].end()
                    context_start = max(0, char_start - 70)
                    context_end = min(len(sentence), char_end + 70)
                    context = sentence[context_start:context_end]
                    hard_required_spans = [
                        match.span()
                        for match in _HARD_REQUIRED_CUE_PATTERN.finditer(context)
                        if not re.search(
                            r"\bnot\s+$",
                            context[:match.start()],
                            re.IGNORECASE,
                        )
                    ]
                    qualification_spans = [
                        match.span()
                        for match in _QUALIFICATION_CUE_PATTERN.finditer(context)
                    ]
                    optional_spans = [
                        match.span() for match in _OPTIONAL_CUE_PATTERN.finditer(context)
                    ]
                    target_position = char_start - context_start
                    hard_required_distance = min(
                        (max(span[0] - (char_start - context_start), 0,
                             target_position - span[1]) for span in hard_required_spans),
                        default=None,
                    )
                    qualification_distance = min(
                        (max(span[0] - target_position, 0,
                             target_position - span[1]) for span in qualification_spans),
                        default=None,
                    )
                    optional_distance = min(
                        (max(span[0] - target_position, 0,
                             target_position - span[1]) for span in optional_spans),
                        default=None,
                    )
                    hard_requirement = (
                        hard_required_distance is not None
                        and hard_required_distance <= 32
                        and (
                            optional_distance is None
                            or hard_required_distance < optional_distance
                        )
                    )
                    qualification = (
                        qualification_distance is not None
                        # The technology must follow the qualifying phrase
                        # directly; don't attach "experience in" to every
                        # item in a later catalogue of roles.
                        and qualification_distance <= 8
                        and optional_distance is None
                    )
                    if hard_requirement or qualification:
                        matches.add(index)
                        break
                if index in matches:
                    break
    return matches


def _is_relevant(job: dict[str, Any], concepts: list[tuple[tuple[str, ...], ...]]) -> bool:
    if len(concepts) == 1:
        if _matched_concepts(concepts, job.get("title")):
            return True
        if _matched_skills(concepts, job.get("required_skills")):
            return True
        if _matched_skills(concepts, job.get("optional_skills")):
            return False
        return bool(_description_required_matches(concepts, job.get("description")))

    title_matches = _matched_concepts(concepts, job.get("title"))
    required_matches = _matched_skills(concepts, job.get("required_skills"))
    optional_matches = _matched_skills(concepts, job.get("optional_skills"))
    generic_skill_matches = _matched_skills(concepts, job.get("skills"))
    # A skill explicitly classified as optional cannot support a match.
    skill_matches = required_matches | (generic_skill_matches - optional_matches)
    title_and_skill_matches = title_matches | skill_matches

    # Strongest evidence: every query concept appears in the title.
    if len(title_matches) == len(concepts):
        return True

    # Skills can complete a partial title match, but cannot qualify a
    # multi-word query without any role/title evidence.
    if title_matches and len(title_and_skill_matches) == len(concepts):
        return True

    # Description is weak evidence. It may complete a substantial title
    # match only when the missing query concepts occur together in one
    # sentence, reducing matches from incidental mentions scattered through
    # a long posting.
    title_threshold = (len(concepts) + 1) // 2
    if len(title_matches) < title_threshold:
        return False

    missing = set(range(len(concepts))) - title_and_skill_matches
    description_matches = _description_required_matches(
        concepts, job.get("description")
    )
    description_matches -= optional_matches - required_matches
    return bool(missing) and missing.issubset(description_matches) and (
        title_and_skill_matches | description_matches
    ) == set(range(len(concepts)))


def filter_relevant_jobs(
    jobs: list[dict[str, Any]],
    query: str | None,
) -> list[dict[str, Any]]:
    """Filter normalized jobs while retaining matching records unchanged.

    An absent, blank, or punctuation-only query leaves the provider results
    untouched. The function does not mutate job records or their URLs.
    """
    if not isinstance(query, str) or not query.strip():
        return list(jobs)

    concepts = _query_concepts(query)
    if not concepts:
        return list(jobs)

    return [job for job in jobs if _is_relevant(job, concepts)]
