import pytest

from app.services.job_relevance import filter_relevant_jobs, normalize_search_query


def job(
    title, *, skills=None, required_skills=None, optional_skills=None,
    description="", company=None, job_id="job-1",
):
    return {
        "id": job_id,
        "source": "test",
        "source_id": job_id,
        "title": title,
        "company": company,
        "description": description,
        "skills": skills or [],
        "required_skills": required_skills,
        "optional_skills": optional_skills,
        "salary": None,
        "location": None,
        "job_url": f"https://jobs.example/{job_id}?source=original",
        "employment_type": None,
        "posted_at": None,
    }


@pytest.mark.parametrize(
    "title",
    ["AI Engineer", "Senior AI Engineer", "Engineer, Artificial Intelligence"],
)
def test_query_matches_role_phrases_and_small_ai_synonym(title):
    listing = job(title)
    assert filter_relevant_jobs([listing], "AI Engineer") == [listing]


@pytest.mark.parametrize(
    ("query", "title"),
    [
        ("Python Developer", "Python Developer"),
        ("React Developer", "Senior React Developer"),
        ("react, developer", "React Developer"),
    ],
)
def test_multiword_queries_match_case_insensitive_title_tokens(query, title):
    listing = job(title)
    assert filter_relevant_jobs([listing], query) == [listing]


def test_skills_can_complete_a_partial_title_match():
    listing = job("Frontend Developer", skills=["React", "TypeScript"])
    assert filter_relevant_jobs([listing], "React Developer") == [listing]


def test_multiword_skills_without_any_title_match_are_not_enough():
    listing = job("Office Assistant", skills=["AI", "Engineer"])
    assert filter_relevant_jobs([listing], "AI Engineer") == []


def test_description_can_complete_a_substantial_title_match():
    listing = job(
        "Platform Engineer",
        description="Experience with Artificial Intelligence is required for this role.",
    )
    assert filter_relevant_jobs([listing], "AI Engineer") == [listing]


def test_incidental_description_mention_does_not_match_unrelated_title():
    listing = job(
        "Content Reviewer",
        description="Coordinates recruiting and reviews postings for AI Engineer roles.",
    )
    assert filter_relevant_jobs([listing], "AI Engineer") == []


def test_description_evidence_must_appear_together_for_multiple_missing_terms():
    listing = job(
        "AI Program Coordinator",
        description="Work with engineers. Use Python in occasional reports.",
    )
    assert filter_relevant_jobs([listing], "AI Engineer Python Developer") == []


def test_unclassified_skill_alone_does_not_qualify_single_technology_query():
    listing = job("Data Analyst", skills=["Python"])
    assert filter_relevant_jobs([listing], "python") == []


def test_explicit_required_skill_qualifies_even_without_title_match():
    listing = job("Senior Data Engineer", required_skills=["React"])
    assert filter_relevant_jobs([listing], "react") == [listing]


def test_optional_only_skill_does_not_qualify():
    listing = job(
        "Full-Stack Developer",
        skills=["React", "Rails"],
        optional_skills=["React"],
        description="React is nice to have; Rails experience is required.",
    )
    assert filter_relevant_jobs([listing], "react") == []


@pytest.mark.parametrize(
    "description",
    [
        "Experience with React is a plus.",
        "React is nice to have.",
        "React is preferred but not required.",
    ],
)
def test_optional_description_language_does_not_qualify(description):
    listing = job("Full-Stack Developer", description=description)
    assert filter_relevant_jobs([listing], "react") == []


def test_full_stack_role_with_explicit_react_requirement_qualifies():
    listing = job(
        "Full-Stack Developer",
        skills=["React", "Rails"],
        description="Experience with React is required to build the customer UI.",
    )
    assert filter_relevant_jobs([listing], "react") == [listing]


def test_react_in_generic_technology_catalogue_does_not_qualify():
    listing = job(
        "Senior Data Engineer",
        skills=["React", "Python", "Spark", "AWS"],
        description=(
            "Our teams work across React, Vue, Angular, Python, Spark, Rails, "
            "and many other technologies and specializations."
        ),
    )
    assert filter_relevant_jobs([listing], "react") == []


def test_broad_experience_catalogue_is_not_treated_as_a_local_requirement():
    listing = job(
        "Senior Data Engineer",
        description=(
            "We have experience with a wide range of technologies including "
            "React, Vue, Angular, Python, Spark, Rails, and AWS."
        ),
    )
    assert filter_relevant_jobs([listing], "react") == []


def test_role_catalogue_does_not_supply_ai_concept_for_title_match():
    listing = job(
        "Senior Data Engineer",
        description=(
            "We place engineers with commercial experience in the following roles: "
            "AI Automation Architect, AI Engineer, AI Data Center Infrastructure Engineer."
        ),
    )
    assert filter_relevant_jobs([listing], "AI Engineer") == []


def test_llm_application_implementation_qualifies_ai_engineer_search():
    listing = job(
        "Tech Lead Full-Stack Rails Engineer",
        description=(
            "Architect and implement LLM-powered web applications in our Rails platform. "
            "The role owns AI integration in product workflows."
        ),
    )
    assert filter_relevant_jobs([listing], "AI Engineer") == [listing]


def test_generic_ai_driven_product_mention_does_not_qualify():
    listing = job(
        "Senior Data Engineer",
        description=(
            "The company builds AI-driven products for investors and serves a large user base."
        ),
    )
    assert filter_relevant_jobs([listing], "AI Engineer") == []


def test_incidental_description_mention_without_requirement_does_not_qualify():
    listing = job(
        "Senior Data Engineer",
        description="The internal dashboard is written in React, but this role focuses on data pipelines.",
    )
    assert filter_relevant_jobs([listing], "react") == []


def test_explicit_required_description_can_qualify_a_technology_query():
    listing = job(
        "Senior Data Engineer",
        description="React experience is required for maintaining our internal operations UI.",
    )
    assert filter_relevant_jobs([listing], "react") == [listing]


def test_optional_title_match_still_qualifies():
    listing = job(
        "Senior React Developer",
        optional_skills=["React"],
        description="React is a bonus skill.",
    )
    assert filter_relevant_jobs([listing], "react") == [listing]


def test_explicit_optional_classification_blocks_weak_multiword_support():
    listing = job(
        "Frontend Developer",
        skills=["React"],
        optional_skills=["React"],
        description="React experience is required for this project.",
    )
    assert filter_relevant_jobs([listing], "React Developer") == []


def test_company_name_alone_is_not_relevance_evidence():
    listing = job("Office Assistant", company="AI Engineer Staffing", skills=[])
    assert filter_relevant_jobs([listing], "AI Engineer") == []


@pytest.mark.parametrize("query", [None, "", "   ", "---"])
def test_missing_blank_or_punctuation_only_query_leaves_results_unchanged(query):
    listings = [job("Office Assistant"), job("AI Engineer", job_id="job-2")]
    assert filter_relevant_jobs(listings, query) == listings


def test_filter_returns_original_records_without_changing_ids_or_apply_urls():
    listing = job("AI Engineer", job_id="remotive:42")
    original_url = listing["job_url"]
    filtered = filter_relevant_jobs([listing], "Artificial Intelligence Engineer")
    assert filtered == [listing]
    assert filtered[0] is listing
    assert filtered[0]["id"] == "remotive:42"
    assert filtered[0]["job_url"] == original_url


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("AI Engineer jobs", "AI Engineer"),
        ("Python Developer job", "Python Developer"),
        ("React Developer vacancies", "React Developer"),
        ("AI Engineer opportunity", "AI Engineer"),
        ("AI Engineer opportunities", "AI Engineer"),
        ("AI Engineer, jobs", "AI Engineer"),
        ("AI Engineer jobs!", "AI Engineer"),
        ("jobs AI Engineer", "AI Engineer"),
        ("AI jobs Engineer", "AI Engineer"),
    ],
)
def test_normalize_search_query_removes_explicit_generic_modifiers(query, expected):
    assert normalize_search_query(query) == expected


@pytest.mark.parametrize(
    "query",
    [
        "job", "jobs", "vacancy", "vacancies", "opportunity", "opportunities",
        "jobs, vacancies!",
    ],
)
def test_generic_only_queries_become_no_role_filter(query):
    assert normalize_search_query(query) is None
