from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models.document import Document
from app.models.project import ResearchProject
from app.models.research_report import ResearchReport
from app.models.research_run import ResearchRun
from app.models.research_source import ResearchSource
from app.models.user import User
from app.models.verified_claim import VerifiedClaim

router = APIRouter()


@router.get("/summary")
def get_dashboard_summary(
    project_id: UUID | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return real, ownership-scoped dashboard counts and recent activity."""
    project_count = db.scalar(
        select(func.count()).select_from(ResearchProject).where(
            ResearchProject.user_id == current_user.id
        )
    ) or 0
    if project_id and db.scalar(
        select(ResearchProject.id).where(
            ResearchProject.id == project_id,
            ResearchProject.user_id == current_user.id,
        )
    ) is None:
        raise HTTPException(status_code=404, detail="Project not found or access denied.")

    run_scope = select(ResearchRun).join(ResearchProject).where(
        ResearchProject.user_id == current_user.id
    )
    document_scope = select(Document).where(Document.user_id == current_user.id)
    source_scope = select(ResearchSource).join(ResearchRun).join(ResearchProject).where(
        ResearchProject.user_id == current_user.id
    )
    claim_scope = select(VerifiedClaim).join(ResearchRun).join(ResearchProject).where(
        ResearchProject.user_id == current_user.id
    )
    report_scope = select(ResearchReport).join(ResearchRun).join(ResearchProject).where(
        ResearchProject.user_id == current_user.id
    )
    if project_id:
        run_scope = run_scope.where(ResearchRun.project_id == project_id)
        document_scope = document_scope.where(Document.project_id == project_id)
        source_scope = source_scope.where(ResearchRun.project_id == project_id)
        claim_scope = claim_scope.where(ResearchRun.project_id == project_id)
        report_scope = report_scope.where(ResearchRun.project_id == project_id)

    runs = list(db.scalars(run_scope.order_by(ResearchRun.created_at.desc()).limit(8)).all())
    reports = list(db.scalars(report_scope.order_by(ResearchReport.created_at.desc()).limit(8)).all())
    run_ids = [run.id for run in runs]
    source_counts = {}
    claim_counts = {}
    if run_ids:
        source_counts = dict(db.execute(
            select(ResearchSource.research_run_id, func.count(ResearchSource.id))
            .where(ResearchSource.research_run_id.in_(run_ids))
            .group_by(ResearchSource.research_run_id)
        ).all())
        claim_counts = dict(db.execute(
            select(VerifiedClaim.research_run_id, func.count(VerifiedClaim.id))
            .where(
                VerifiedClaim.research_run_id.in_(run_ids),
                VerifiedClaim.verification_status == "supported",
            )
            .group_by(VerifiedClaim.research_run_id)
        ).all())

    def count(statement):
        return db.scalar(select(func.count()).select_from(statement.subquery())) or 0

    return {
        "total_projects": project_count,
        "research_runs": count(run_scope),
        "completed_runs": db.scalar(
            select(func.count()).select_from(ResearchRun)
            .join(ResearchProject)
            .where(ResearchProject.user_id == current_user.id,
                   ResearchRun.status == "completed",
                   *([ResearchRun.project_id == project_id] if project_id else []))
        ) or 0,
        "sources_collected": count(source_scope),
        "verified_claims": db.scalar(
            select(func.count()).select_from(VerifiedClaim)
            .join(ResearchRun).join(ResearchProject)
            .where(ResearchProject.user_id == current_user.id,
                   VerifiedClaim.verification_status == "verified",
                   *([ResearchRun.project_id == project_id] if project_id else []))
        ) or 0,
        "uploaded_documents": count(document_scope),
        "generated_reports": db.scalar(
            select(func.count()).select_from(ResearchReport)
            .join(ResearchRun).join(ResearchProject)
            .where(
                ResearchProject.user_id == current_user.id,
                ResearchReport.generation_status == "completed",
                *([ResearchRun.project_id == project_id] if project_id else []),
            )
        ) or 0,
        "recent_research": [
            {
                "id": run.id,
                "project_id": run.project_id,
                "project_name": run.project.title,
                "title": run.research_topic,
                "status": run.status,
                "progress": run.progress,
                "created_at": run.created_at,
                "completed_at": run.completed_at,
                "sources_count": source_counts.get(run.id, 0),
                "verified_claims_count": claim_counts.get(run.id, 0),
            }
            for run in runs
        ],
        "recent_reports": [
            {
                "id": report.id,
                "research_run_id": report.research_run_id,
                "title": report.title,
                "project_name": report.research_run.project.title,
                "research_topic": report.research_run.research_topic,
                "research_status": report.research_run.status,
                "report_format": report.report_format,
                "generation_status": report.generation_status,
                "created_at": report.created_at,
                "has_file": bool(report.file_path),
                "content": report.content,
            }
            for report in reports
        ],
    }
