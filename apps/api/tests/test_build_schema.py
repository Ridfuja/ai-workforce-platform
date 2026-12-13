from app.build_routes import BuildRead


def test_queued_build_contract_exposes_safe_status() -> None:
    build = BuildRead(
        id="00000000-0000-0000-0000-000000000001",
        organisation_id="00000000-0000-0000-0000-000000000002",
        project_id="00000000-0000-0000-0000-000000000003",
        brief_id="00000000-0000-0000-0000-000000000004",
        revision=1,
        status="queued",
        provider_key=None,
        model_key=None,
        error_message=None,
    )
    assert build.status == "queued"
