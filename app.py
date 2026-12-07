"""Control Group Consortium - Flask + SQLite web application.

Request flow: browser -> Flask route -> SQL query on consortium.db -> Jinja
template -> HTML. Run with `python app.py` and open http://127.0.0.1:8080
"""
import os
import re
import sqlite3

from flask import Flask, abort, render_template, request

app = Flask(__name__)
DATABASE = os.path.join(app.root_path, "consortium.db")


# ---------------------------------------------------------------- Database

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row  # row["FacilityName"] instead of row[2]
    return conn


def query(sql, params=()):
    """Run one SELECT and return all of its rows. Values go in through params."""
    conn = get_db_connection()
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return rows


def load_queries():
    """Read Q1-Q8 from queries.sql, so the site and the submitted file agree.

    Returns {1: {"question": "...", "sql": "..."}, ...}.
    """
    path = os.path.join(app.root_path, "queries.sql")
    with open(path, encoding="utf-8") as file:
        parts = re.split(r"^-- Q(\d+)\. ", file.read(), flags=re.MULTILINE)
    queries = {}
    for number, body in zip(parts[1::2], parts[2::2]):
        question, sql = body.split("\n", 1)
        queries[int(number)] = {"question": question, "sql": sql.strip()}
    return queries


QUERIES = load_queries()


# ---------------------------------------------------------------- Resources

PAGE_SIZE = 6

# Equipment and facilities are read with the same column names, so both kinds
# share one search and one pair of templates. An equipment item's facility is
# its open row (ValidTo IS NULL) in EquipmentLocationHistory.
RESOURCES = {
    "equipment": """
        SELECT e.EquipmentId AS Id, e.EquipmentName AS Name, e.EquipmentType AS Type,
               e.Status, e.Capabilities, e.UsageRestrictions, e.QualificationRequirements,
               e.CurrentConfiguration, f.FacilityId, f.FacilityName, s.SiteName
        FROM Equipment AS e
        LEFT JOIN EquipmentLocationHistory AS h
               ON h.EquipmentId = e.EquipmentId AND h.ValidTo IS NULL
        LEFT JOIN Facility AS f ON f.FacilityId = h.FacilityId
        LEFT JOIN Site AS s ON s.SiteId = f.SiteId""",
    "facility": """
        SELECT f.FacilityId AS Id, f.FacilityName AS Name, f.FacilityType AS Type,
               f.Status, f.Capabilities, f.UsageRestrictions, f.QualificationRequirements,
               f.CurrentConfiguration, f.FacilityId, f.FacilityName, s.SiteName
        FROM Facility AS f
        JOIN Site AS s ON s.SiteId = f.SiteId""",
}

# "Featured" shows these three instruments first, then the rest by ID.
SORTS = {
    "equipment": "CASE Id WHEN 2 THEN 1 WHEN 6 THEN 2 WHEN 4 THEN 3 ELSE 4 END, Id",
    "facility": "Id",
}

EVENTS = {
    "equipment": """
        SELECT v.EventType, r.ReservedStart, r.ReservedEnd, r.ReservationStatus
        FROM EventEquipment AS r
        JOIN Event AS v ON v.EventId = r.EventId
        WHERE r.EquipmentId = ?
        ORDER BY r.ReservedStart DESC, r.EventEquipmentId DESC LIMIT 8""",
    "facility": """
        SELECT v.EventType, r.ReservedStart, r.ReservedEnd, r.ReservationStatus
        FROM EventFacility AS r
        JOIN Event AS v ON v.EventId = r.EventId
        WHERE r.FacilityId = ?
        ORDER BY r.ReservedStart DESC, r.EventFacilityId DESC LIMIT 8""",
}


def search_resources(kind, text="", type_="", facility="", sort="featured"):
    """Search the directory. Empty filters are left out of the WHERE clause."""
    where, params = [], []
    if text:
        where.append("instr(lower(SearchText), lower(?)) > 0")
        params.append(text)
    if type_:
        where.append("Type = ?")
        params.append(type_)
    if facility:
        where.append("FacilityId = ?")
        params.append(facility)
    sql = f"""
        SELECT * FROM (
            SELECT *, Name || '|' || COALESCE(FacilityName, '') || '|' ||
                   COALESCE(SiteName, '') || '|' || COALESCE(Capabilities, '') || '|' ||
                   replace(Type, '_', ' ') AS SearchText
            FROM ({RESOURCES[kind]}))"""
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY " + ("Name" if sort == "name" else SORTS[kind])
    return query(sql, params)


@app.template_filter("nice")
def nice(value):
    """optical_microscope -> Optical microscope"""
    text = str(value or "—").replace("_", " ")
    return text[0].upper() + text[1:]


# ------------------------------------------------------------------ Results

# The name, description and displayed columns of each query. "label" and
# "value" are the columns drawn in the bar chart; Q6 is a detail list without one.
RESULTS = {
    1: {"name": "Facility usage", "month": "UsageMonth",
        "description": "Actual facility-use hours by month.",
        "chart": "Recorded usage hours", "label": "FacilityName", "value": "ActualUsageHours",
        "columns": {"UsageMonth": "Month", "FacilityName": "Facility",
                    "ActualUsageHours": "Actual hours"}},
    2: {"name": "Equipment maintenance",
        "description": "Reserved maintenance and calibration hours by equipment.",
        "chart": "Planned service hours", "label": "EquipmentName", "value": "PlannedServiceHours",
        "columns": {"EquipmentName": "Equipment", "ServiceEvents": "Service events",
                    "MaintenanceHours": "Maintenance h", "CalibrationHours": "Calibration h",
                    "PlannedServiceHours": "Total h"}},
    3: {"name": "Request response time",
        "description": "Average time to the first staff decision by institution.",
        "chart": "Average hours to first decision", "label": "InstitutionName", "value": "AvgHoursToFirstDecision",
        "columns": {"InstitutionName": "Institution", "SubmittedRequests": "Requests",
                    "RequestsWithDecision": "With decision",
                    "RequestsWithoutDecision": "Without decision",
                    "AvgHoursToFirstDecision": "Avg. hours"}},
    4: {"name": "Staff hours",
        "description": "Actual versus planned work hours for comparable assignments.",
        "chart": "Actual minus planned hours", "label": "StaffName",
        "value": "ActualMinusPlannedHours", "chart_sides": ("Below plan", "Above plan"),
        "columns": {"StaffName": "Staff member", "ComparedAssignments": "Compared",
                    "ComparablePlannedHours": "Planned h", "ActualWorkHours": "Actual h",
                    "ActualMinusPlannedHours": "Difference h"}},
    5: {"name": "Funding costs", "month": "BillingMonth",
        "description": "Base charges, signed adjustments and net cost by funding source and month.",
        "chart": "Net cost", "label": "FundingSourceName", "value": "NetUSD",
        "columns": {"BillingMonth": "Month", "FundingSourceName": "Funding source",
                    "BaseUSD": "Base USD", "AdjustmentsUSD": "Adjustments USD",
                    "NetUSD": "Net USD"}},
    6: {"name": "Shared charges",
        "description": "Finalized usage charges shared by multiple experiments or payers.",
        "columns": {"UsageId": "Use ID", "ResourceOrWorker": "Resource",
                    "ExperimentName": "Experiment", "PayerName": "Payer",
                    "ChargeUSD": "Charge USD"}},
    7: {"name": "Access denial rates", "month": "AccessMonth",
        "description": "Denied attempts as a share of logged access attempts by resource and month.",
        "chart": "Denied share of access attempts", "label": "ResourceName", "value": "DenialPct",
        "columns": {"AccessMonth": "Month", "ResourceType": "Resource type",
                    "ResourceName": "Resource", "Attempts": "Attempts", "Denied": "Denied",
                    "DenialPct": "Denial %"}},
    8: {"name": "Cross-institution research",
        "description": "Experiments involving more than one institution by project.",
        "chart": "Cross-institution experiments", "label": "ProjectName", "value": "CrossInstitutionExperiments",
        "columns": {"ProjectName": "Project", "TotalExperiments": "Experiments",
                    "CrossInstitutionExperiments": "Cross-institution",
                    "CrossInstitutionPct": "Share %"}},
}


def make_bars(items, centered=False):
    """Scale bars by magnitude. A centered chart uses half the track per side."""
    largest = max((abs(value or 0) for _, value, _ in items), default=0)
    scale = (50 if centered else 100) / largest if largest else 0
    return [
        {"label": label, "text": text, "width": round(abs(value or 0) * scale, 1),
         "negative": (value or 0) < 0}
        for label, value, text in items
    ]


def summarize(number, rows):
    """Describe the main result in one sentence, computed from the current rows."""
    if not rows:
        return "No records match this query."
    top = rows[0]  # every query sorts its most important row first
    if number == 1:
        total = sum(row["ActualUsageHours"] for row in rows)
        if not total:
            return "Recorded usage for this month rounds to 0.00 hours."
        return (f"{top['FacilityName']} recorded the most use: {top['ActualUsageHours']:.2f} "
                f"of {total:.2f} hours ({100 * top['ActualUsageHours'] / total:.0f}%).")
    if number == 2:
        total = sum(row["PlannedServiceHours"] for row in rows)
        return (f"{top['EquipmentName']} accounts for {top['PlannedServiceHours']:.2f} of "
                f"{total:.2f} planned service hours across all instruments.")
    if number == 3:
        answered = [row for row in rows if row["AvgHoursToFirstDecision"] is not None]
        if not answered:
            return "No request has a decision yet."
        fastest = answered[-1]
        return (f"{top['InstitutionName']} waits longest for a first decision, "
                f"{top['AvgHoursToFirstDecision']:.1f} hours on average, against "
                f"{fastest['AvgHoursToFirstDecision']:.1f} for {fastest['InstitutionName']}.")
    if number == 4:
        gap = top["ActualMinusPlannedHours"]
        if gap is None:
            return "No completed assignment has a work log yet."
        if gap == 0:
            return "Actual and planned hours match at the displayed precision."
        return (f"{top['StaffName']} has the largest gap: {abs(gap):.2f} hours "
                f"{'over' if gap > 0 else 'under'} the planned time across "
                f"{top['ComparedAssignments']} assignments.")
    if number == 5:
        total = sum(row["NetUSD"] for row in rows)
        return (f"{top['FundingSourceName']} had the highest net amount "
                f"({cell(top['NetUSD'], 'NetUSD')}). The total was {cell(total, 'NetUSD')}.")
    if number == 6:
        uses = len({row["UsageId"] for row in rows})
        total = sum(row["ChargeUSD"] for row in rows)
        return (f"{uses} uses were split into {len(rows)} charges "
                f"totalling ${total:,.2f}.")
    if number == 7:
        attempts = sum(row["Attempts"] for row in rows)
        denied = sum(row["Denied"] for row in rows)
        return (f"{denied} of {attempts} attempts were denied. The highest rate was "
                f"{top['DenialPct']:.1f}% ({top['ResourceName']}, {top['Denied']} of "
                f"{top['Attempts']}).")
    cross = sum(row["CrossInstitutionExperiments"] for row in rows)
    total = sum(row["TotalExperiments"] for row in rows)
    return f"{cross} of {total} experiments involve researchers from more than one institution."


@app.template_filter("cell")
def cell(value, column):
    """Format one result value according to its column name."""
    if value is None:
        return "—"
    if column.endswith("USD"):
        return f"-${-value:,.2f}" if value < 0 else f"${value:,.2f}"
    if column.endswith("Pct"):
        return f"{value:.1f}%"
    if column == "ActualMinusPlannedHours":
        return f"{value:+.2f}" if value else "0.00"
    if isinstance(value, float):
        return f"{value:,.2f}"
    return value


# -------------------------------------------------------------------- Pages

@app.route("/")
def resources():
    args = request.args
    kind = args.get("kind", "equipment")
    if kind not in RESOURCES:
        abort(404)
    filters = {"q": args.get("q", "").strip(), "type": args.get("type", ""),
               "facility": args.get("facility", "") if kind == "equipment" else "",
               "sort": "name" if args.get("sort") == "name" else "featured"}
    found = search_resources(kind, filters["q"], filters["type"], filters["facility"],
                             filters["sort"])

    last_page = max(1, (len(found) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(max(args.get("page", 1, type=int), 1), last_page)
    start = (page - 1) * PAGE_SIZE
    directory_filters = {key: value for key, value in filters.items() if value}
    if filters["sort"] == "featured":
        directory_filters.pop("sort")
    if page > 1:
        directory_filters["page"] = page
    return render_template(
        "resources.html", kind=kind, filters=filters, total=len(found),
        items=found[start:start + PAGE_SIZE], page=page, last_page=last_page,
        directory_filters=directory_filters,
        types=sorted({row["Type"] for row in search_resources(kind)}),
        facilities=query("SELECT FacilityId, FacilityName FROM Facility ORDER BY FacilityId"))


@app.route("/<any(equipment, facility):kind>/<int:resource_id>")
def resource(kind, resource_id):
    rows = query(f"SELECT * FROM ({RESOURCES[kind]}) WHERE Id = ?", (resource_id,))
    if not rows:
        abort(404)
    related = []
    if kind == "facility":
        related = search_resources("equipment", facility=resource_id)
    # Carry the directory state across related resource details as well.
    directory_kind = request.args.get("directory_kind", kind)
    if directory_kind not in RESOURCES:
        directory_kind = kind
    directory_filters = {
        key: request.args[key] for key in ("q", "type", "facility", "sort", "page")
        if request.args.get(key)
    }
    return render_template("resource.html", kind=kind, item=rows[0], related=related,
                           directory_kind=directory_kind, directory_filters=directory_filters,
                           events=query(EVENTS[kind], (resource_id,)))


@app.route("/results")
@app.route("/results/<int:number>")
def results(number=1):
    if number not in RESULTS:
        abort(404)
    result = RESULTS[number]
    rows = query(QUERIES[number]["sql"])

    # Monthly results show one month at a time, by default the latest.
    months, month = [], None
    if "month" in result:
        months = sorted({row[result["month"]] for row in rows})
        month = request.args.get("month")
        if month not in months:
            month = months[-1] if months else None
        rows = [row for row in rows if row[result["month"]] == month]

    bars = []
    chart_sides = result.get("chart_sides")
    if "value" in result:
        value = result["value"]
        if number == 5 and any(row[value] < 0 for row in rows):
            chart_sides = ("Net credit", "Net cost")
        bars = make_bars([(row[result["label"]], row[value], cell(row[value], value))
                          for row in rows], centered=bool(chart_sides))

    # Key figures above the results, for the whole database.
    totals = query("""
        SELECT (SELECT COUNT(*) FROM AccessRequest) AS Requests,
               (SELECT COUNT(*) FROM Event
                WHERE EventType = 'experiment_session'
                  AND Status = 'completed') AS CompletedSessions,
               (SELECT SUM(unixepoch(ActualEnd) - unixepoch(ActualStart)) / 3600.0
                FROM UsageRecord
                WHERE EventFacilityId IS NOT NULL) AS FacilityHours,
               (SELECT SUM(a.AllocatedAmount) / 100.0
                FROM ChargeAllocation AS a
                LEFT JOIN ChargeAdjustment AS j ON j.AdjustmentId = a.AdjustmentId
                JOIN Charge AS c ON c.ChargeId = COALESCE(a.ChargeId, j.ChargeId)
                WHERE c.Status = 'finalized') AS NetCost
    """)[0]
    return render_template("results.html", results=RESULTS, number=number, result=result,
                           rows=rows, months=months, month=month, bars=bars, totals=totals,
                           summary=summarize(number, rows), chart_sides=chart_sides)


@app.errorhandler(404)
def page_not_found(error):
    return render_template("error.html"), 404


if __name__ == "__main__":
    app.run(port=int(os.environ.get("PORT", 8080)), debug=True, use_reloader=False)
