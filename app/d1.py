from fastapi import HTTPException, Request

def database(request: Request):
    env = request.scope.get("env")
    db = getattr(env, "DB", None) if env is not None else None
    if db is None:
        raise HTTPException(status_code=503, detail="d1_database_not_bound")
    return db

def _plain(value):
    return value.to_py() if hasattr(value, "to_py") else value

async def rows(request: Request, sql: str, *params):
    db = database(request)
    stmt = db.prepare(sql)
    if params:
        stmt = stmt.bind(*params)
    result = _plain(await stmt.all())
    return [_plain(row) for row in result.get("results", [])]

async def first(request: Request, sql: str, *params):
    db = database(request)
    stmt = db.prepare(sql)
    if params:
        stmt = stmt.bind(*params)
    result = await stmt.first()
    return _plain(result) if result is not None else None

async def run(request: Request, sql: str, *params):
    db = database(request)
    stmt = db.prepare(sql)
    if params:
        stmt = stmt.bind(*params)
    return _plain(await stmt.run())
