# Playlist Bridge

**Live Demo:** [https://playlist-bridge-three.vercel.app/](https://playlist-bridge-three.vercel.app/)

Playlist Bridge is a full-stack web application designed to seamlessly transfer and sync playlists between major music streaming platforms, starting with Spotify and YouTube Music.

## 🚀 Architecture & Tech Stack

This project is built for a modern, scalable, and serverless-first environment. 

*   **Frontend (Vercel)**: React/Vite powered frontend ensuring global edge delivery and lightning-fast load times.
*   **Backend (Render)**: Python/FastAPI backend offering high-performance async endpoint resolution and structured concurrency.
*   **Database (Supabase / PostgreSQL)**: Fully managed Postgres database handling relational mapping between users, external service identities, and transfer history.

### Why this stack? (Trade-offs & Decisions)
1.  **FastAPI vs Django/Flask**: FastAPI was chosen for its native async capabilities and automatic OpenAPI (Swagger) documentation generation via Pydantic. It's exceptionally performant for IO-bound operations (like waiting for Spotify/YouTube API responses) compared to standard WSGI frameworks.
2.  **Supabase vs standard RDS**: Supabase provides a powerful Postgres instance with built-in connection pooling (pgbouncer) out of the box, which is critical when integrating with highly concurrent serverless/edge environments.
3.  **Vercel + Render**: Decoupling the frontend (Vercel) from the backend (Render) allows independent scaling. Render's background worker capabilities and cron jobs make it a great fit for long-running playlist synchronization tasks without the complexity of managing a full Kubernetes cluster for the MVP.

### 💸 Infrastructure Costing (Zero-Cost Deployment)
A major advantage of this architecture is that it leverages generous generous free tiers from modern cloud providers, resulting in a **$0/month** operational cost for the current traffic load:
*   **Vercel (Hobby Plan)**: Free frontend hosting, edge network routing, and CI/CD.
*   **Render (Free Tier)**: Free backend web service hosting.
*   **Supabase (Free Tier)**: Generous allowance for Postgres databases, auth (if needed), and API requests.

## 📚 API Documentation

Once the backend is running, FastAPI automatically generates interactive API documentation.
You can access the Swagger UI at:
*   `http://localhost:5000/docs` (Local)
*   `https://api.yourdomain.com/docs` (Production)

## 🧪 Testing

We use `pytest` for rigorous testing of our API endpoints and internal services, ensuring that integrations with third-party providers do not break unexpectedly.

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run the test suite
pytest tests/ -v
```

## 📄 Further Documentation

*   [Incident Postmortem Example](./docs/incident_postmortem.md)
