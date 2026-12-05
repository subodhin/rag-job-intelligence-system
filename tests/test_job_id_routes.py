from app import main
from app.models.schemas import JobTrackingRequest


def test_apply_and_tracking_routes_accept_both_provider_id_forms(monkeypatch):
    observed = {"events": [], "tracking": []}
    monkeypatch.setattr(
        main,
        "get_external_jobs",
        lambda: [
            {"id": 123, "title": "Remotive role", "job_url": "https://jobs.example/remotive"},
            {
                "id": "arbeitnow:123",
                "title": "Arbeitnow role",
                "job_url": "https://jobs.example/arbeitnow",
            },
        ],
    )
    monkeypatch.setattr(
        main,
        "record_job_event",
        lambda user_id, job_id, event_type: observed["events"].append(
            (user_id, job_id, event_type)
        ),
    )
    monkeypatch.setattr(
        main,
        "track_job",
        lambda user_id, job_id, status: observed["tracking"].append(
            (user_id, job_id, status)
        ) or {"success": True},
    )
    session = {"user_id": "guest-a"}
    remotive_apply = main.apply_to_job("123", session)
    arbeitnow_apply = main.apply_to_job("arbeitnow:123", session)
    assert remotive_apply.status_code == 307
    assert remotive_apply.headers["location"] == "https://jobs.example/remotive"
    assert arbeitnow_apply.status_code == 307
    assert arbeitnow_apply.headers["location"] == "https://jobs.example/arbeitnow"
    assert main.update_job_tracking(
        "123", JobTrackingRequest(status="applied"), session
    ) == {"success": True}
    assert main.update_job_tracking(
        "arbeitnow:123", JobTrackingRequest(status="applied"), session
    ) == {"success": True}
    assert observed["events"] == [
        ("guest-a", 123, "apply_clicked"),
        ("guest-a", "arbeitnow:123", "apply_clicked"),
    ]
    assert observed["tracking"] == [
        ("guest-a", 123, "applied"),
        ("guest-a", "arbeitnow:123", "applied"),
    ]


def test_saved_job_storage_uses_collision_safe_string_ids(monkeypatch):
    from app.tools import job_tools

    stored = []

    class Cursor:
        def execute(self, query, params=()):
            stored.append(params)

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(job_tools, "create_user", lambda user_id: None)
    monkeypatch.setattr(job_tools, "get_connection", Connection)
    monkeypatch.setattr(job_tools, "NEON_DATABASE_URL", None)

    job_tools.save_job(
        "guest-a", {"id": 123, "title": "Remotive role", "job_url": "https://jobs.example/r"}
    )
    job_tools.save_job(
        "guest-a",
        {
            "id": "arbeitnow:123",
            "title": "Arbeitnow role",
            "job_url": "https://jobs.example/a",
        },
    )

    assert [params[1] for params in stored] == ["123", "arbeitnow:123"]
