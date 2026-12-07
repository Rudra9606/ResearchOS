from uuid import uuid4


def test_dashboard_summary_uses_authenticated_user_and_project_scope(client, auth_headers):
    project = client.post(
        "/api/v1/projects/",
        json={"title": "Dashboard project", "research_topic": "Real counts"},
        headers=auth_headers,
    ).json()

    response = client.get(
        f"/api/v1/dashboard/summary?project_id={project['id']}",
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    summary = response.json()
    assert summary["total_projects"] >= 1
    assert summary["research_runs"] == 0
    assert summary["completed_runs"] == 0
    assert summary["sources_collected"] == 0
    assert summary["verified_claims"] == 0
    assert summary["uploaded_documents"] == 0
    assert summary["generated_reports"] == 0
    assert summary["recent_research"] == []
    assert summary["recent_reports"] == []


def test_dashboard_summary_rejects_another_users_project(client, auth_headers):
    response = client.get(
        f"/api/v1/dashboard/summary?project_id={uuid4()}",
        headers=auth_headers,
    )
    assert response.status_code == 404


def test_rag_ask_requires_backend_query_field(client, auth_headers):
    project = client.post(
        "/api/v1/projects/",
        json={"title": "RAG schema", "research_topic": "Request validation"},
        headers=auth_headers,
    ).json()

    wrong_field = client.post(
        "/api/v1/rag/ask",
        json={"question": "What is in the file?", "project_id": project["id"]},
        headers=auth_headers,
    )
    assert wrong_field.status_code == 422
    assert "query" in wrong_field.text
