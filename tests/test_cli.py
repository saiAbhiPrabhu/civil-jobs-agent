import json


def test_cli_json(feed, capsys):
    from civiljobs.cli import main

    main(["--feed", str(feed / "jobs.json"), "search", "--level", "intern", "--json"])
    out = json.loads(capsys.readouterr().out)
    assert out["total_matches"] == 1
    main(["--feed", str(feed / "jobs.json"), "call", "list_target_firms", '{"hiring_only": true}'])
    out = json.loads(capsys.readouterr().out)
    assert out["count"] == 4
    main(["tools-schema", "--format", "chat"])
    out = json.loads(capsys.readouterr().out)
    assert len(out) == 7
