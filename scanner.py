#!/usr/bin/env python3
"""Teaching Vacancies scanner - filters jobs by postcode area and emails results."""

import json
import os
import smtplib
import urllib.request
from datetime import date
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

API_BASE = "https://teaching-vacancies.service.gov.uk/api/v1/jobs.json"
POSTCODE_PREFIXES = os.environ.get("POSTCODE_PREFIXES", "NW6").upper().split(",")
EMAIL_TO = os.environ.get("EMAIL_TO", "")
EMAIL_FROM = os.environ.get("EMAIL_FROM", "")
EMAIL_PASSWORD = os.environ.get("EMAIL_PASSWORD", "")
SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
RESULTS_FILE = "results.json"


def fetch_all_jobs():
    jobs = []
    page = 1
    while True:
        url = f"{API_BASE}?page={page}"
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read().decode())
        batch = payload.get("data", [])
        if not batch:
            break
        jobs.extend(batch)
        if len(batch) < 10:
            break
        page += 1
    return jobs


def matches_area(job):
    loc = job.get("jobLocation", {}).get("address", {})
    postcode = (loc.get("postalCode") or "").upper().strip()
    return any(postcode.startswith(prefix.strip()) for prefix in POSTCODE_PREFIXES)


def format_job_html(job):
    title = job.get("title", "Unknown title")
    url = job.get("url", "#")
    org = job.get("hiringOrganization", {}).get("name", "")
    loc = job.get("jobLocation", {}).get("address", {})
    postcode = loc.get("postalCode", "")
    locality = loc.get("addressLocality", "")
    deadline = job.get("validThrough", "")[:10] if job.get("validThrough") else "—"
    salary_obj = job.get("baseSalary", {}).get("value", {})
    salary = ""
    if salary_obj:
        lo = salary_obj.get("minValue", "")
        hi = salary_obj.get("maxValue", "")
        unit = salary_obj.get("unitText", "")
        if lo and hi:
            salary = f"£{lo:,.0f} – £{hi:,.0f} {unit}"
        elif lo:
            salary = f"£{lo:,.0f} {unit}"

    return f"""
    <tr>
      <td style="padding:8px;border-bottom:1px solid #eee;">
        <a href="{url}" style="font-weight:bold;color:#1a56db;text-decoration:none;">{title}</a><br>
        <span style="color:#555;">{org}</span>
      </td>
      <td style="padding:8px;border-bottom:1px solid #eee;">{locality} {postcode}</td>
      <td style="padding:8px;border-bottom:1px solid #eee;">{salary or '—'}</td>
      <td style="padding:8px;border-bottom:1px solid #eee;">{deadline}</td>
    </tr>"""


def build_email_html(jobs):
    today = date.today().strftime("%d %B %Y")
    prefixes = ", ".join(POSTCODE_PREFIXES)
    rows = "".join(format_job_html(j) for j in jobs)

    if not jobs:
        body = f"<p>No teaching vacancies found in <strong>{prefixes}</strong> today ({today}).</p>"
    else:
        body = f"""
        <p>Found <strong>{len(jobs)}</strong> teaching {"vacancy" if len(jobs) == 1 else "vacancies"}
        in <strong>{prefixes}</strong> as of {today}.</p>
        <table style="border-collapse:collapse;width:100%;font-family:sans-serif;font-size:14px;">
          <thead>
            <tr style="background:#f3f4f6;">
              <th style="padding:8px;text-align:left;">Role / School</th>
              <th style="padding:8px;text-align:left;">Location</th>
              <th style="padding:8px;text-align:left;">Salary</th>
              <th style="padding:8px;text-align:left;">Deadline</th>
            </tr>
          </thead>
          <tbody>{rows}</tbody>
        </table>"""

    return f"""<!DOCTYPE html>
<html><body style="font-family:sans-serif;max-width:800px;margin:auto;padding:20px;">
  <h2 style="color:#1a56db;">Teaching Vacancies — {prefixes}</h2>
  {body}
  <hr style="margin-top:30px;">
  <p style="color:#888;font-size:12px;">
    Source: <a href="https://teaching-vacancies.service.gov.uk">teaching-vacancies.service.gov.uk</a>
  </p>
</body></html>"""


def send_email(subject, html_body):
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = EMAIL_FROM
    msg["To"] = EMAIL_TO
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
        server.ehlo()
        server.starttls()
        server.login(EMAIL_FROM, EMAIL_PASSWORD)
        server.sendmail(EMAIL_FROM, EMAIL_TO, msg.as_string())


def save_results(jobs):
    with open(RESULTS_FILE, "w") as f:
        json.dump({"date": str(date.today()), "count": len(jobs), "jobs": jobs}, f, indent=2)


def main():
    print("Fetching jobs from Teaching Vacancies API...")
    all_jobs = fetch_all_jobs()
    print(f"Total jobs fetched: {len(all_jobs)}")

    matched = [j for j in all_jobs if matches_area(j)]
    print(f"Jobs matching {POSTCODE_PREFIXES}: {len(matched)}")

    save_results(matched)

    if not EMAIL_TO or not EMAIL_FROM or not EMAIL_PASSWORD:
        print("Email credentials not set — skipping email. Results saved to results.json.")
        if matched:
            for j in matched:
                loc = j.get("jobLocation", {}).get("address", {})
                print(f"  - {j.get('title')} @ {j.get('hiringOrganization', {}).get('name')} [{loc.get('postalCode')}]")
        return

    today = date.today().strftime("%d %b %Y")
    subject = f"Teaching Vacancies {', '.join(POSTCODE_PREFIXES)} — {len(matched)} found ({today})"
    html = build_email_html(matched)
    send_email(subject, html)
    print(f"Email sent to {EMAIL_TO}")


if __name__ == "__main__":
    main()
