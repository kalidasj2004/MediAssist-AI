"""Automated Medical Report Upload, Extraction, Health Alert & Summary API."""

import json
from io import BytesIO
from pathlib import Path
from flask import Blueprint, Response, current_app, jsonify, request, send_file, session

from app.database import get_db, log_activity
from app.services.document_guard import detect_document_kind
from app.services.health_alert_service import (
    EDUCATIONAL_NOTE,
    build_report_summary,
    evaluate_lab_result,
)
from app.services.ocr_service import get_ocr_capabilities
from app.services.extraction_engine import extract_report_unified
from app.services.report_extractor import (
    ReportFileError,
    extract_report_metadata,
    validate_and_save_report,
)
from app.services.report_intelligence import (
    analyze_test_relationships,
    build_ai_report_summary,
    categorize_lab_test,
    compare_reports,
    group_results_by_category,
)
from app.utils.auth_decorators import login_required

reports_bp = Blueprint("reports", __name__, url_prefix="/api/reports")


def _serialize_report_row(row) -> dict:
    has_file = bool(row["stored_filename"])
    return {
        "id": row["id"],
        "title": row["title"],
        "report_date": row["report_date"],
        "lab_name": row["lab_name"],
        "patient_age": row["patient_age"],
        "patient_sex": row["patient_sex"],
        "fasting_status": row["fasting_status"],
        "notes": row["notes"],
        "original_filename": row["original_filename"],
        "mime_type": row["mime_type"],
        "file_size_bytes": row["file_size_bytes"],
        "extraction_method": row["extraction_method"],
        "extraction_status": row["extraction_status"],
        "extraction_message": row["extraction_message"],
        "raw_extracted_text": row["raw_extracted_text"],
        "has_file": has_file,
        "file_url": f"/api/reports/{row['id']}/file" if has_file else None,
        "download_url": f"/api/reports/{row['id']}/summary-download",
        "summary": {
            "total_tests": row["total_tests"],
            "normal_count": row["normal_count"],
            "above_count": row["above_count"],
            "below_count": row["below_count"],
            "verification_count": row["verification_count"],
            "critical_count": row["critical_count"],
        },
        "created_at": row["created_at"],
    }


def _serialize_result_row(row) -> dict:
    guidance = json.loads(row["guidance_json"]) if row["guidance_json"] else {}
    return {
        "id": row["id"],
        "test_name": row["test_name"],
        "value_raw": row["value_raw"],
        "value_num": row["value_num"],
        "unit": row["unit"],
        "ref_low": row["ref_low"],
        "ref_high": row["ref_high"],
        "ref_text": row["ref_text"],
        "comparison_status": row["comparison_status"],
        "alert_level": row["alert_level"],
        "direction": row["direction"],
        "needs_verification": bool(row["needs_verification"]),
        "confidence": row["confidence"] or "medium",
        "lab_flag": row["lab_flag"],
        "ref_source": guidance.get("ref_source", "uploaded_report" if (row["ref_low"] is not None or row["ref_high"] is not None) else "unavailable"),
        "ref_source_detail": guidance.get("ref_source_detail", ""),
        "guidance": guidance,
    }


def _build_important_findings(serialized_results: list[dict]) -> list[dict]:
    findings = []
    for r in serialized_results:
        if r["alert_level"] == "critical":
            findings.append(
                {
                    "test_name": r["test_name"],
                    "alert_level": "critical",
                    "summary": r["guidance"].get("what_happened", "")
                    + " Prompt medical assessment is strongly advised.",
                }
            )
        elif r["alert_level"] == "attention":
            findings.append(
                {
                    "test_name": r["test_name"],
                    "alert_level": "attention",
                    "summary": r["guidance"].get("what_happened", ""),
                }
            )
        elif r["alert_level"] == "verification":
            findings.append(
                {
                    "test_name": r["test_name"],
                    "alert_level": "verification",
                    "summary": f"{r['test_name']}: unable to determine — verify the value and reference range on the original document.",
                }
            )
    return findings


def _load_full_report(db, report_id: int, user_id: int) -> dict | None:
    report_row = db.execute(
        "SELECT * FROM medical_reports WHERE id = ? AND user_id = ?",
        (report_id, user_id),
    ).fetchone()
    if report_row is None:
        return None
    result_rows = db.execute(
        "SELECT * FROM medical_report_results WHERE report_id = ? ORDER BY id ASC",
        (report_id,),
    ).fetchall()
    serialized_results = [_serialize_result_row(r) for r in result_rows]
    # Apply fallback reference ranges live for previously saved rows missing a range
    ctx = {
        "patient_age": report_row["patient_age"],
        "patient_sex": report_row["patient_sex"],
        "fasting_status": report_row["fasting_status"],
    }
    for i, item in enumerate(serialized_results):
        ref_clean = (item.get("ref_text") or "").strip().lower()
        is_missing = ref_clean in ("", "not supplied", "reference range not supplied", "reference range unavailable", "n/a", "none", "-", "—")
        if item.get("value_num") is not None and is_missing and item.get("ref_low") is None and item.get("ref_high") is None:
            re_eval = evaluate_lab_result(
                {
                    "test_name": item["test_name"],
                    "value_raw": item["value_raw"],
                    "unit": item["unit"],
                    "ref_text": "",
                },
                ctx,
            )
            serialized_results[i] = {
                **item,
                "ref_low": re_eval["ref_low"],
                "ref_high": re_eval["ref_high"],
                "ref_text": re_eval["ref_text"] if re_eval["ref_source"] == "reference_database" else "Reference range unavailable",
                "ref_source": re_eval["ref_source"],
                "ref_source_detail": re_eval["guidance"].get("ref_source_detail", ""),
                "comparison_status": re_eval["comparison_status"],
                "alert_level": re_eval["alert_level"],
                "direction": re_eval["direction"],
                "needs_verification": re_eval["needs_verification"],
                "guidance": re_eval["guidance"],
            }
            item = serialized_results[i]
        ckey, ctitle = categorize_lab_test(item["test_name"])
        item["category_key"] = ckey
        item["category_title"] = ctitle

    categories = group_results_by_category(serialized_results)
    relationships = analyze_test_relationships(categories)
    payload = _serialize_report_row(report_row)
    payload["summary"]["normal_count"] = sum(1 for r in serialized_results if r["comparison_status"] in ("within_range", "normal"))
    payload["summary"]["above_count"] = sum(1 for r in serialized_results if r["comparison_status"] == "above_range")
    payload["summary"]["below_count"] = sum(1 for r in serialized_results if r["comparison_status"] == "below_range")
    payload["summary"]["critical_count"] = sum(1 for r in serialized_results if r["alert_level"] == "critical")
    payload["summary"]["range_unavailable_count"] = sum(1 for r in serialized_results if r["comparison_status"] == "reference_range_unavailable")
    payload["summary"]["verification_count"] = sum(1 for r in serialized_results if r["comparison_status"] == "unable_to_determine")
    payload["summary"]["important_findings"] = _build_important_findings(serialized_results)
    payload["results"] = serialized_results
    payload["categories"] = categories
    payload["relationships"] = relationships
    payload["ai_summary"] = build_ai_report_summary(
        payload, serialized_results, categories, relationships
    )
    return payload


@reports_bp.route("/compare", methods=["GET"])
@login_required
def compare_user_reports():
    """Compare two medical reports belonging to the logged-in user (strict unit match)."""
    prev_id = request.args.get("previous_id", type=int)
    curr_id = request.args.get("current_id", type=int)
    if not prev_id or not curr_id:
        return jsonify({"error": "Provide both previous_id and current_id."}), 400
    if prev_id == curr_id:
        return jsonify({"error": "Select two different reports to compare."}), 400

    db = get_db()
    prev_rep = _load_full_report(db, prev_id, session["user_id"])
    curr_rep = _load_full_report(db, curr_id, session["user_id"])
    if prev_rep is None or curr_rep is None:
        return jsonify({"error": "One or both reports were not found."}), 404

    return jsonify(compare_reports(prev_rep, curr_rep))


@reports_bp.route("", methods=["GET"])
@login_required
def list_reports():
    """List saved medical reports for the logged-in user + OCR capability."""
    db = get_db()
    rows = db.execute(
        """
        SELECT * FROM medical_reports
        WHERE user_id = ?
        ORDER BY created_at DESC, id DESC
        """,
        (session["user_id"],),
    ).fetchall()
    return jsonify(
        {
            "reports": [_serialize_report_row(r) for r in rows],
            "total": len(rows),
            "ocr": get_ocr_capabilities(),
        }
    )


@reports_bp.route("/upload-analyze", methods=["POST"])
@login_required
def upload_and_analyze_report():
    """Fully automated pipeline: Upload -> Read -> Extract -> Validate -> Analyze -> Save."""
    if "file" not in request.files:
        return jsonify({"error": "Please upload a PDF, JPG, JPEG, or PNG medical report."}), 400

    file_storage = request.files["file"]
    try:
        file_meta = validate_and_save_report(
            file_storage=file_storage,
            upload_root=current_app.config["UPLOAD_FOLDER"],
        )
    except ReportFileError as exc:
        return jsonify({"error": str(exc)}), 400

    # Stage 1: Unified multi-strategy extraction (digital PDF / preprocessed TSV table OCR / text reconciliation)
    extraction = extract_report_unified(file_meta["file_path"], file_meta["mime_type"])
    raw_text = extraction["raw_text"]

    # Backend Document-Type Guard: reject prescriptions BEFORE running any lab analysis or DB insert!
    doc_check = detect_document_kind(raw_text)
    if doc_check["kind"] == "prescription":
        try:
            Path(file_meta["file_path"]).unlink(missing_ok=True)
        except OSError:
            pass
        return jsonify(
            {
                "error": "This appears to be a medical prescription. Please upload it in the Prescription Analysis section.",
                "detected_type": "prescription",
                "redirect_to": "/prescriptions/digital",
                "reason": doc_check["reason"],
            }
        ), 422

    # Stage 2: Automatic metadata & reconciled laboratory test rows
    auto_meta = extract_report_metadata(raw_text)
    extracted_rows = extraction.get("structured_rows") or []

    context = {
        "patient_age": auto_meta["patient_age"],
        "patient_sex": auto_meta["patient_sex"],
        "fasting_status": auto_meta["fasting_status"],
        "lab_name": auto_meta["lab_name"],
    }

    # Stage 3: Automatic validation & Smart Health Alert evaluation
    evaluated = []
    for row in extracted_rows:
        item = evaluate_lab_result(row, context=context)
        item["confidence"] = row.get("confidence", "medium")
        item["lab_flag"] = row.get("lab_flag")
        # Low-confidence extraction is always flagged for user review
        if item["confidence"] == "low" and not item["needs_verification"]:
            item["needs_verification"] = True
        evaluated.append(item)

    summary = build_report_summary(evaluated)

    title_base = Path(file_meta["original_filename"]).stem.replace("_", " ").replace("-", " ").strip()
    title = (title_base.title() if title_base else "Uploaded Medical Report")[:120]

    extraction_status = extraction["extraction_status"]
    if extraction_status == "extracted" and not evaluated:
        extraction_status = "no_tests_detected"
        extraction_msg = (
            "Text was extracted from the report, but no structured laboratory test rows "
            "with values could be identified automatically. View the original document "
            "and extracted text below."
        )
    else:
        extraction_msg = extraction["message"]

    db = get_db()
    cursor = db.execute(
        """
        INSERT INTO medical_reports (
            user_id, title, report_date, lab_name, patient_age, patient_sex,
            fasting_status, original_filename, stored_filename, file_path,
            mime_type, file_size_bytes, extraction_method, extraction_status,
            extraction_message, raw_extracted_text,
            total_tests, normal_count, above_count, below_count,
            verification_count, critical_count
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            session["user_id"],
            title,
            auto_meta["report_date"],
            auto_meta["lab_name"],
            auto_meta["patient_age"],
            auto_meta["patient_sex"],
            auto_meta["fasting_status"],
            file_meta["original_filename"],
            file_meta["stored_filename"],
            file_meta["file_path"],
            file_meta["mime_type"],
            file_meta["file_size_bytes"],
            extraction["extraction_method"],
            extraction_status,
            extraction_msg,
            raw_text or None,
            summary["total_tests"],
            summary["normal_count"],
            summary["above_count"],
            summary["below_count"],
            summary["verification_count"],
            summary["critical_count"],
        ),
    )
    report_id = cursor.lastrowid

    for item in evaluated:
        db.execute(
            """
            INSERT INTO medical_report_results (
                report_id, test_name, value_raw, value_num, unit,
                ref_low, ref_high, ref_text, comparison_status,
                alert_level, direction, needs_verification,
                confidence, lab_flag, guidance_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                report_id,
                item["test_name"],
                item["value_raw"],
                item["value_num"],
                item["unit"],
                item["ref_low"],
                item["ref_high"],
                item["ref_text"],
                item["comparison_status"],
                item["alert_level"],
                item["direction"],
                1 if item["needs_verification"] else 0,
                item["confidence"],
                item["lab_flag"],
                json.dumps(item["guidance"]),
            ),
        )
    db.commit()

    log_activity(
        user_id=session["user_id"],
        action_type="report_analyzed",
        description=f"Uploaded and analyzed report '{file_meta['original_filename']}' ({summary['total_tests']} tests detected).",
        entity_type="medical_report",
        entity_id=report_id,
    )

    report_payload = _load_full_report(db, report_id, session["user_id"])
    return jsonify(
        {
            "message": "Report uploaded and processed automatically.",
            "report": report_payload,
            "completeness_audit": extraction.get("completeness_audit"),
        }
    ), 201


@reports_bp.route("/<int:report_id>", methods=["GET"])
@login_required
def get_report(report_id: int):
    db = get_db()
    payload = _load_full_report(db, report_id, session["user_id"])
    if payload is None:
        return jsonify({"error": "Medical report not found."}), 404
    return jsonify({"report": payload})


@reports_bp.route("/<int:report_id>/file", methods=["GET"])
@login_required
def get_report_file(report_id: int):
    """Serve the original uploaded PDF/image only to its owning user."""
    db = get_db()
    row = db.execute(
        """
        SELECT file_path, mime_type, original_filename
        FROM medical_reports
        WHERE id = ? AND user_id = ?
        """,
        (report_id, session["user_id"]),
    ).fetchone()
    if row is None or not row["file_path"]:
        return jsonify({"error": "Uploaded document not found."}), 404

    reports_dir = (Path(current_app.config["UPLOAD_FOLDER"]) / "reports").resolve()
    target = Path(row["file_path"]).resolve()
    if reports_dir not in target.parents or not target.is_file():
        return jsonify({"error": "Stored document file is missing."}), 404

    data = target.read_bytes()
    return send_file(
        BytesIO(data),
        mimetype=row["mime_type"] or "application/octet-stream",
        download_name=row["original_filename"] or target.name,
    )


@reports_bp.route("/<int:report_id>/results/<int:result_id>", methods=["PATCH"])
@login_required
def correct_extracted_result(report_id: int, result_id: int):
    """Optional correction of an uncertain extracted result; re-runs analysis & summary."""
    db = get_db()
    report_row = db.execute(
        "SELECT * FROM medical_reports WHERE id = ? AND user_id = ?",
        (report_id, session["user_id"]),
    ).fetchone()
    if report_row is None:
        return jsonify({"error": "Medical report not found."}), 404

    existing = db.execute(
        "SELECT * FROM medical_report_results WHERE id = ? AND report_id = ?",
        (result_id, report_id),
    ).fetchone()
    if existing is None:
        return jsonify({"error": "Test result row not found."}), 404

    data = request.get_json(silent=True) or {}
    context = {
        "patient_age": report_row["patient_age"],
        "patient_sex": report_row["patient_sex"],
        "fasting_status": report_row["fasting_status"],
        "lab_name": report_row["lab_name"],
    }
    updated_input = {
        "test_name": (data.get("test_name") if data.get("test_name") is not None else existing["test_name"]),
        "value_raw": (data.get("value_raw") if data.get("value_raw") is not None else existing["value_raw"]),
        "unit": (data.get("unit") if data.get("unit") is not None else existing["unit"]),
        "ref_text": (data.get("ref_text") if data.get("ref_text") is not None else existing["ref_text"]),
    }
    evaluated = evaluate_lab_result(updated_input, context=context)

    db.execute(
        """
        UPDATE medical_report_results
        SET test_name = ?, value_raw = ?, value_num = ?, unit = ?,
            ref_low = ?, ref_high = ?, ref_text = ?, comparison_status = ?,
            alert_level = ?, direction = ?, needs_verification = ?,
            confidence = ?, guidance_json = ?
        WHERE id = ? AND report_id = ?
        """,
        (
            evaluated["test_name"],
            evaluated["value_raw"],
            evaluated["value_num"],
            evaluated["unit"],
            evaluated["ref_low"],
            evaluated["ref_high"],
            evaluated["ref_text"],
            evaluated["comparison_status"],
            evaluated["alert_level"],
            evaluated["direction"],
            1 if evaluated["needs_verification"] else 0,
            "high" if not evaluated["needs_verification"] else "low",
            json.dumps(evaluated["guidance"]),
            result_id,
            report_id,
        ),
    )

    # Refresh parent summary counts
    all_rows = db.execute(
        "SELECT test_name, comparison_status, alert_level, guidance_json FROM medical_report_results WHERE report_id = ?",
        (report_id,),
    ).fetchall()
    summary = build_report_summary(
        [
            {
                "test_name": r["test_name"],
                "comparison_status": r["comparison_status"],
                "alert_level": r["alert_level"],
                "guidance": json.loads(r["guidance_json"]) if r["guidance_json"] else {},
            }
            for r in all_rows
        ]
    )
    db.execute(
        """
        UPDATE medical_reports
        SET total_tests = ?, normal_count = ?, above_count = ?, below_count = ?,
            verification_count = ?, critical_count = ?
        WHERE id = ?
        """,
        (
            summary["total_tests"],
            summary["normal_count"],
            summary["above_count"],
            summary["below_count"],
            summary["verification_count"],
            summary["critical_count"],
            report_id,
        ),
    )
    db.commit()

    return jsonify(
        {
            "message": "Result corrected and re-analyzed.",
            "report": _load_full_report(db, report_id, session["user_id"]),
        }
    )


@reports_bp.route("/<int:report_id>/summary-download", methods=["GET"])
@login_required
def download_report_summary(report_id: int):
    """Download a clean text summary of the analyzed medical report."""
    db = get_db()
    report = _load_full_report(db, report_id, session["user_id"])
    if report is None:
        return jsonify({"error": "Medical report not found."}), 404

    s = report["summary"]
    lines = [
        "MEDIASSIST AI — ANALYZED MEDICAL REPORT SUMMARY",
        "=" * 55,
        f"Report Title : {report['title']}",
        f"Original File: {report['original_filename'] or 'N/A'}",
        f"Lab Name     : {report['lab_name'] or 'Not detected'}",
        f"Report Date  : {report['report_date'] or 'Not detected'}",
        f"Patient Info : Age {report['patient_age'] or '—'} | Sex {report['patient_sex'] or '—'} | Fasting: {report['fasting_status'] or 'unknown'}",
        "",
        "OVERALL SUMMARY",
        "-" * 55,
        f"Total Tests Identified : {s['total_tests']}",
        f"Within Reference Range : {s['normal_count']}",
        f"Above Reference Range  : {s['above_count']}",
        f"Below Reference Range  : {s['below_count']}",
        f"Needs Verification     : {s['verification_count']}",
        f"Potentially Critical   : {s['critical_count']}",
        "",
        "DETAILED TEST FINDINGS",
        "-" * 55,
    ]
    for idx, r in enumerate(report["results"], start=1):
        g = r.get("guidance") or {}
        lines.append(
            f"{idx}. {r['test_name']}: {r['value_raw']} {r['unit']} "
            f"(Ref: {r['ref_text']}) -> [{r['alert_level'].upper()}]"
        )
        if g.get("what_happened"):
            lines.append(f"   What happened: {g['what_happened']}")
        if g.get("when_to_seek_help"):
            lines.append(f"   Guidance: {g['when_to_seek_help']}")
        lines.append("")

    lines.append("=" * 55)
    lines.append(EDUCATIONAL_NOTE)

    filename = f"mediassist-summary-{report_id}.txt"
    return Response(
        "\n".join(lines),
        mimetype="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@reports_bp.route("/<int:report_id>", methods=["DELETE"])
@login_required
def delete_report(report_id: int):
    """Delete a saved medical report, its results, and the stored file."""
    db = get_db()
    row = db.execute(
        "SELECT id, title, file_path FROM medical_reports WHERE id = ? AND user_id = ?",
        (report_id, session["user_id"]),
    ).fetchone()
    if row is None:
        return jsonify({"error": "Medical report not found."}), 404

    if row["file_path"]:
        reports_dir = (Path(current_app.config["UPLOAD_FOLDER"]) / "reports").resolve()
        target = Path(row["file_path"]).resolve()
        if reports_dir in target.parents and target.exists():
            target.unlink(missing_ok=True)

    db.execute("DELETE FROM medical_reports WHERE id = ?", (report_id,))
    db.commit()

    log_activity(
        user_id=session["user_id"],
        action_type="report_deleted",
        description=f"Deleted medical report '{row['title']}'.",
        entity_type="medical_report",
        entity_id=report_id,
    )
    return jsonify({"message": "Medical report deleted."})
