from app.rag.retrieval.keyword import keyword_or_query


def test_import_app_tools_and_investigation() -> None:
    import app.investigation as investigation
    import app.tools as tools

    assert tools.list_tools
    assert investigation.EvidenceLedger
    from app.tools.registry import list_tools

    assert list_tools()


def test_keyword_or_query_keeps_technical_identifiers() -> None:
    query = keyword_or_query(
        "Checkout latency and QueuePool timeouts on payment-service with pg_stat_activity"
    )
    assert "queuepool" in query
    assert "pg_stat_activity" in query
    assert " | " in query
    assert "the" not in query.split(" | ")


def test_keyword_queries_for_audit_terms() -> None:
    for text in (
        "QueuePool",
        "idle in transaction",
        "pg_stat_activity",
        "max_connections",
        "connection pool overflow",
        "PayOrbis",
        "RabbitMQ unacked messages",
        "payment-service 1.12.4",
    ):
        built = keyword_or_query(text)
        assert built
        assert " & " not in built
