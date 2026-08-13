# Incident Postmortem: Playlist Transfer Failures

**Date:** 2026-08-10  
**Status:** Resolved  
**Author:** Shrey

## Summary
For approximately 45 minutes, users attempting to transfer large playlists (over 1000 tracks) from Spotify to YouTube Music experienced consistent timeout errors (HTTP 504 Gateway Timeout). The issue was diagnosed as connection pool exhaustion on the backend interacting with Supabase, exacerbated by long-running third-party API calls holding database connections open.

## Impact
- ~200 playlist transfers failed.
- Users received standard 504 error pages instead of graceful degradation or background queue notifications.

## Timeline (UTC)
- **14:00** - Alert triggered: 5xx error rate exceeded 5% on the `/api/transfers/start` endpoint.
- **14:05** - Checked logs using `kubectl logs -l app=playlist-bridge-backend --tail=100`. Discovered multiple `sqlalchemy.exc.TimeoutError: QueuePool limit of size 5 overflow 10 reached`.
- **14:10** - Executed into a pod (`kubectl exec -it <pod-name> -- /bin/bash`) and used `top` and `netstat -anp | grep 5432`. CPU and Memory were normal, but connections to the Supabase Postgres port (6543/5432) were saturated in `ESTABLISHED` states, while threads were waiting.
- **14:15** - Looked at the code path for `/api/transfers/start`. Realized that the database session (`SessionLocal`) was being opened at the start of the FastAPI request (via dependency injection) and held open synchronously while the backend made hundreds of sequential `httpx` calls to YouTube Music's API.
- **14:25** - Applied a hotfix to release the DB connection before initiating the long-running third-party sync, and explicitly update the DB only upon completion. 
- **14:35** - Pushed hotfix, CI/CD pipeline built and deployed the new image.
- **14:45** - Monitored logs. Pool exhaustion resolved. Error rates returned to 0%.

## Root Cause
Long-running I/O bound tasks (API calls to YouTube Music) were executed within the context of a FastAPI route dependency that held a synchronous SQLAlchemy database session open. When many users triggered these simultaneously, the connection pool was exhausted, causing subsequent requests to fail while waiting for a connection.

## Resolution & Prevention
1. **Immediate Fix:** Refactored the endpoint to fetch necessary data, close the DB session, and then perform the third-party API syncing.
2. **Long-Term Fix:** Implement a background task queue (e.g., Celery or Python's `asyncio.create_task`) for long-running operations. The HTTP response should immediately return a `202 Accepted` with a Job ID, rather than holding the HTTP connection and DB session open.
3. **Monitoring:** Added specific alerts for SQLAlchemy QueuePool timeouts in Datadog/Sentry to catch this before user impact.
