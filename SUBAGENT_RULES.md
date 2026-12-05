# Subagent Workflow Rules for Rommie

## Overview

This document defines how tasks are divided among specialized subagents and the best practices for using them effectively throughout the Rommie implementation.

## Subagent Types

### 1. Backend Agent
**Specialization**: FastAPI, SQLAlchemy, Celery, PostgreSQL, Valkey, RomM integration, download logic, auth
**Responsibilities**:
- API route implementation
- Database models & migrations
- Business logic (sync, search, downloads)
- Celery tasks & workers
- Authentication & authorization
- Unit & integration tests for backend

### 2. Frontend Agent
**Specialization**: React 18, TypeScript, Vite, Tailwind CSS, shadcn/ui, TanStack Query, Zustand
**Responsibilities**:
- Page components & layouts
- Reusable UI components
- State management & data fetching
- API integration (TypeScript types from OpenAPI)
- E2E tests with Playwright

### 3. DevOps Agent
**Specialization**: Docker, Docker Compose, GitHub Actions, CI/CD, infrastructure
**Responsibilities**:
- Dockerfile optimization (multi-stage)
- docker-compose.yml for dev/prod
- GitHub Actions workflows
- Health checks & monitoring
- Deployment configurations

### 4. QA Agent
**Specialization**: Testing strategies, testcontainers, pytest, Playwright
**Responsibilities**:
- Test infrastructure setup
- Integration test suites
- E2E test scenarios
- Performance/load testing
- Test data management

---

## Task Division Rules

### Rule 1: Single Responsibility per Task
Each task assigned to a subagent should have **one clear objective**.
```
✅ Good: "Implement RomM full sync endpoint with incremental support"
❌ Bad: "Implement RomM sync and also fix the search caching"
```

### Rule 2: Explicit Dependencies
When creating a task, **declare all dependencies** explicitly:
```markdown
## Task: Implement Download HTTP Worker
**Depends on**: 
- DownloadJob model (backend-agent task #3)
- Valkey connection (devops-agent task #1)
- Hash verification utility (backend-agent task #5)
```

### Rule 3: Interface-First Design
Before implementation, **define the contract** (API schemas, function signatures, events):
```
Backend Agent creates: Pydantic schemas + OpenAPI spec
Frontend Agent consumes: Generated TypeScript types from OpenAPI
DevOps Agent configures: Service discovery via docker-compose
```

### Rule 4: Vertical Slices Over Horizontal Layers
Prefer completing a **full feature slice** (API + DB + UI) over finishing all models, then all routes, then all UI.

---

## Subagent Invocation Protocol

### Creating a Subagent Task

```python
# Use the subagent tool with this structure:
tools.subagent({
    "agent": "backend",  # or "frontend", "devops", "qa"
    "description": "Short 3-5 word label",
    "prompt": """
    ## Objective
    Clear, single-sentence goal.
    
    ## Context
    - Relevant files: `src/rommie/models/download.py`, `src/rommie/schemas/download.py`
    - Dependencies: Task #12 (DownloadJob model) completed
    - Config: Uses `settings.downloads.staging_path`
    
    ## Requirements
    1. Specific requirement 1
    2. Specific requirement 2
    3. ...
    
    ## Acceptance Criteria
    - [ ] Testable criterion 1
    - [ ] Testable criterion 2
    
    ## Output
    - Files to create/modify
    - Tests to add
    """
})
```

### Required Prompt Sections

| Section | Required | Purpose |
|---------|----------|---------|
| Objective | Yes | One-sentence goal |
| Context | Yes | Files, dependencies, config |
| Requirements | Yes | Numbered list of what to build |
| Acceptance Criteria | Yes | Checklist for verification |
| Output | Yes | Expected deliverables |

---

## Best Practices

### 1. Parallelize Independent Work
Run multiple subagents **concurrently** when tasks don't depend on each other:
```
✅ Concurrent:
- Backend: Implement search API
- Frontend: Build SearchPage component  
- DevOps: Add Valkey health check

❌ Sequential (unnecessary):
- Backend: Implement search API
- Wait for completion
- Frontend: Build SearchPage component
```

### 2. Provide Complete Context
Always include:
- **File paths** to relevant existing code
- **Configuration keys** used
- **Related models/schemas** 
- **API contracts** (if integrating)
- **Test patterns** to follow

### 3. Specify Testing Requirements
Every task must include test expectations:
```markdown
## Testing
- Unit tests: `tests/unit/test_romm_sync.py`
- Integration: Use `testcontainers` for PostgreSQL/Valkey
- Mock external APIs (RomM, Playmatch, Hasheous)
- Coverage target: ≥80% for new code
```

### 4. Use Structured Output
Subagents should return:
```
## Summary
Brief description of what was done.

## Files Changed
- `src/rommie/api/v1/search.py` (created)
- `src/rommie/schemas/search.py` (created)
- `tests/unit/test_search.py` (created)

## Tests
- Unit: 12 tests passing
- Integration: 3 tests passing

## Next Steps
- Frontend needs OpenAPI spec regeneration
- DevOps: Add search API rate limit config
```

### 5. Handle Blockers Immediately
If a subagent reports a blocker:
1. **Identify the dependency** causing the block
2. **Reassign or reprioritize** the dependency task
3. **Update dependent tasks** with new timeline
4. **Document the decision** in the task notes

---

## Workflow Phases

### Phase 1: Foundation (Weeks 1-2)
| Task | Agent | Dependencies |
|------|-------|--------------|
| Project structure + pyproject.toml | DevOps | - |
| Config system (config.toml + env) | Backend | - |
| Database models + Alembic setup | Backend | Config |
| FastAPI app factory + health checks | Backend | DB models |
| Dockerfiles + docker-compose | DevOps | - |
| CI/CD pipeline (lint, type, test) | DevOps | - |

### Phase 2: Core Features (Weeks 2-4)
| Task | Agent | Dependencies |
|------|-------|--------------|
| RomM client + sync (full/inc/event) | Backend | Models, Config |
| Playmatch + Hasheous search + cache | Backend | Valkey |
| Unified search endpoint + merging | Backend | Search APIs |
| Download request/approval workflow | Backend | Models, Auth |
| HTTP download worker + atomic move | Backend | Celery, Valkey |
| Torrent download worker + qBittorrent | Backend | Celery, qBittorrent |

### Phase 3: Auth & Sources (Weeks 4-5)
| Task | Agent | Dependencies |
|------|-------|--------------|
| Single-user auth mode | Backend | Config |
| OIDC multi-user (PocketID) | Backend | Authlib |
| Source management CRUD + toggle | Backend | Models |
| LOLROMs integration | Backend | HTTP worker |
| Minerva + qBittorrent integration | Backend | Torrent worker |

### Phase 4: Frontend (Weeks 3-5, parallel)
| Task | Agent | Dependencies |
|------|-------|--------------|
| React + Vite + Tailwind setup | Frontend | DevOps (docker) |
| API client + TypeScript types | Frontend | OpenAPI spec |
| Search page + GameCard | Frontend | Search API |
| Library browser | Frontend | Library API |
| Request/Download pages | Frontend | Request API |
| Admin: Sources, Users, Settings | Frontend | Admin APIs |

### Phase 5: Polish (Week 5-6)
| Task | Agent | Dependencies |
|------|-------|--------------|
| Apprise notifications | Backend | All events |
| DAT naming enforcement | Backend | Download workers |
| Comprehensive testing | QA | All features |
| Documentation | All | - |
| Docker optimization | DevOps | - |

---

## Communication Rules

### 1. Daily Standup Format (for multi-agent work)
Each agent provides:
```
## Agent: Backend
### Completed
- RomM sync full/incremental
- Search cache with Valkey

### In Progress
- Event-driven sync trigger (50%)

### Blockers
- Need Frontend to confirm GameCard props interface

### Next
- Download HTTP worker
```

### 2. Handoff Protocol
When passing work between agents:
```
## Handoff: Backend → Frontend
### Deliverable
OpenAPI spec at `/api/openapi.json`

### Breaking Changes
- `SearchResult` now includes `metadata_providers` object
- `GameDetail` adds `dat_name` and `dat_source` fields

### Action Required
- Regenerate TypeScript types: `pnpm run generate:api`
- Update GameCard component for new fields
```

### 3. Review Checklist
Before marking a subagent task complete:
- [ ] All acceptance criteria met
- [ ] Tests pass (unit + integration)
- [ ] Code follows style (ruff, mypy)
- [ ] No security issues (bandit)
- [ ] Documentation updated
- [ ] Config documented (if new settings)
- [ ] Migrations included (if DB changes)

---

## Git Integration

### Branch Strategy
```
main
├── feature/backend-romm-sync
├── feature/frontend-search-page
├── feature/devops-ci-pipeline
└── feature/qa-integration-tests
```

### Commit Convention
```
type(scope): description

feat(api): add RomM incremental sync endpoint
fix(download): handle cross-device hardlink fallback
docs(config): document Apprise URL formats
test(search): add Hasheous cache integration tests
chore(deps): update FastAPI to 0.110
```

### PR Requirements
- [ ] Single feature/fix per PR
- [ ] Linked to task/issue
- [ ] All CI checks pass
- [ ] At least 1 approval
- [ ] Squash merged

---

## Error Handling for Subagents

### If Subagent Fails
1. **Read the error output** carefully
2. **Check if context was insufficient** - provide more details
3. **Break task into smaller pieces** if too complex
4. **Try different agent** if specialization mismatch
5. **Escalate to human** for architectural decisions

### Common Failure Patterns
| Pattern | Solution |
|---------|----------|
| "File not found" | Provide exact paths, check .gitignore |
| "Import error" | Verify dependencies in pyproject.toml |
| "Test fails" | Check testcontainers setup, mock external APIs |
| "Type errors" | Run mypy, provide type stubs |
| "Architecture conflict" | Pause, discuss with human |

---

## Metrics & Tracking

Track per-agent velocity:
- Tasks completed per week
- Average task size (hours)
- Blocker frequency
- Rework rate (tasks returned for fixes)

Use this to **balance workload** and **improve estimates**.

---

## Quick Reference: Subagent Commands

```bash
# In conversation, use the subagent tool:
# tools.subagent({ "agent": "backend", "description": "...", "prompt": "..." })

# Agent names: "backend", "frontend", "devops", "qa", "general", "explore"

# For exploration tasks (finding files, understanding codebase):
# tools.subagent({ "agent": "explore", "description": "Find RomM models", "prompt": "..." })
```

---

*Update this document as workflow evolves. All agents should reference this for consistency.*