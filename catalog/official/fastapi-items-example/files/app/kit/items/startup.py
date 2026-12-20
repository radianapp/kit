async def init_items(app) -> None:
    """Hook lifespan: siapkan penyimpanan in-memory."""
    app.state.items = {}
