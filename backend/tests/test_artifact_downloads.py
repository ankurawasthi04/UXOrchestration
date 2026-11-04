import io
import uuid
import zipfile
from types import SimpleNamespace

from app import main
from app.models import GeneratedFile, Run


def test_artifact_endpoints_read_the_worker_run_directory(monkeypatch, tmp_path):
    run = SimpleNamespace(id=uuid.uuid4(), run_id=str(uuid.uuid4()))
    artifact = SimpleNamespace(id=uuid.uuid4(), run_id=run.id, path="index.html")
    source = tmp_path / str(run.id) / "source"
    source.mkdir(parents=True)
    (source / artifact.path).write_text("<h1>Generated</h1>", encoding="utf-8")
    monkeypatch.setattr(main.settings, "workspace_root", str(tmp_path))

    class FakeQuery:
        def filter_by(self, **kwargs):
            assert kwargs == {"run_id": run.id}
            return self

        def all(self):
            return [artifact]

    class FakeSession:
        def get(self, model, key):
            return run if model is Run and key == run.id else artifact if model is GeneratedFile and key == artifact.id else None

        def query(self, model):
            assert model is GeneratedFile
            return FakeQuery()

    db = FakeSession()
    archive_response = main.download_artifact_archive(run.id, db)
    with zipfile.ZipFile(io.BytesIO(archive_response.body)) as archive:
        assert archive.namelist() == ["index.html"]
        assert archive.read("index.html") == b"<h1>Generated</h1>"
    assert main.download_artifact(artifact.id, db).body == b"<h1>Generated</h1>"
    assert main.read_artifact_content(artifact.id, db).body == b"<h1>Generated</h1>"
