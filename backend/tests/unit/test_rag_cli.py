from app.rag.cli import build_parser


def test_cli_subcommands_exist() -> None:
    parser = build_parser()
    for name in (
        "validate",
        "check-embeddings",
        "ingest",
        "versions",
        "validate-index",
        "retrieve",
        "context",
        "evaluate",
        "evaluate-investigation",
    ):
        argv = [name] if name not in {"retrieve", "context"} else [name, "--query", "payments"]
        args = parser.parse_args(argv)
        assert callable(args.func)
