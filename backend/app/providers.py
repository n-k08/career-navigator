"""Job adapters fetch only approved public endpoints. User URLs are stored, never fetched."""

import re
import time
from html import unescape
from typing import Protocol

import httpx
from fastapi import HTTPException


class JobProvider(Protocol):
    def search(self, query: str, location: str) -> list[dict]: ...


class ArbeitnowProvider:
    _cache: dict = {}

    def search(self, query, location):
        key = (query.lower(), location.lower())
        if key in self._cache and self._cache[key][0] > time.time() - 900:
            return self._cache[key][1]
        try:
            with httpx.Client(timeout=20, follow_redirects=False) as client:
                response = client.get(
                    "https://www.arbeitnow.com/api/job-board-api",
                    headers={"User-Agent": "CareerPilotAI/0.1 (local career research)"},
                )
                response.raise_for_status()
                data = response.json()
            jobs = []
            for job in data.get("data", [])[:100]:
                loc = str(job.get("location", "")) + (" · Remote" if job.get("remote") else "")
                if (
                    query
                    and query.lower()
                    not in (str(job.get("title", "")) + " " + str(job.get("description", ""))).lower()
                ):
                    continue
                if location and location.lower() not in loc.lower():
                    continue
                description = unescape(re.sub("<[^>]+>", " ", str(job.get("description", ""))))[:50000]
                url = str(job.get("url", ""))
                jobs.append(
                    {
                        "title": str(job["title"])[:200],
                        "company": str(job["company_name"])[:200],
                        "location": loc[:200],
                        "description": description,
                        "url": url if url.startswith("https://") else "",
                        "job_type": ", ".join(job.get("job_types", []))[:80] or "Not specified",
                        "source": "Arbeitnow public API",
                    }
                )
            self._cache[key] = (time.time(), jobs)
            return jobs
        except (httpx.HTTPError, ValueError, KeyError):
            raise HTTPException(
                503, "Arbeitnow is unavailable. You can still import a job description manually."
            )


PROVIDERS = {"arbeitnow": ArbeitnowProvider()}
