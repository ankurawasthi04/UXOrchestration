"""Persistent SRS analysis progress and single-run locking."""
import json
import os
from contextlib import contextmanager
from pathlib import Path


class AnalysisAlreadyRunning(RuntimeError):
    pass


def progress_for(archive: Path) -> dict:
    path = archive / 'analysis-progress.json'
    if not path.is_file():
        try:
            report = json.loads((archive / 'extraction-report.json').read_text(encoding='utf-8'))
            total = int(report.get('chunk_count', 0))
        except (OSError, ValueError, AttributeError, TypeError):
            total = 0
        completed = (archive / 'requirements.md').is_file()
        return {'status': 'completed' if completed else 'pending', 'total_chunks': total,
                'completed_chunks': total if completed else 0, 'current_chunk': None,
                'message': 'Saved requirements draft is available.' if completed else 'Extracted SRS is ready to analyze or resume.',
                'error': None}
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
        return {key: value.get(key) for key in (
            'status', 'total_chunks', 'completed_chunks', 'current_chunk',
            'message', 'error', 'updated_at'
        )}
    except (OSError, ValueError, AttributeError):
        return {'status': 'pending', 'total_chunks': 0, 'completed_chunks': 0,
                'current_chunk': None, 'message': 'Waiting for analysis', 'error': None}


def mark_failed(archive: Path, error: Exception) -> dict:
    """Ensure unexpected exceptions become a visible, resumable failure state."""
    from datetime import datetime, timezone
    import tempfile

    current = progress_for(archive)
    current.update({'status': 'failed', 'current_chunk': None,
                    'message': 'Analysis stopped. Completed sections are saved and can be resumed.',
                    'error': f'{type(error).__name__}: {error}'[:800],
                    'updated_at': datetime.now(timezone.utc).isoformat()})
    path = archive / 'analysis-progress.json'
    fd, temporary = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=archive)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as target:
            json.dump(current, target, ensure_ascii=False)
            target.flush()
            os.fsync(target.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return current


def _process_marker(pid: int) -> str | None:
    try:
        stat = Path(f'/proc/{pid}/stat').read_text(encoding='ascii')
        return stat.rsplit(')', 1)[1].split()[19]
    except (OSError, IndexError):
        return None


def _pid_is_alive(pid: int, marker: str | None = None) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        current_marker = _process_marker(pid)
        return current_marker == marker if marker is not None and current_marker is not None else True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


@contextmanager
def analysis_lock(archive: Path):
    """Avoid duplicate provider work when a browser retries an in-flight request."""
    lock_path = archive / 'analysis.lock'
    descriptor = None
    for _attempt in range(2):
        try:
            descriptor = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            pid = os.getpid()
            marker = _process_marker(pid)
            os.write(descriptor, f'{pid}:{marker or "unknown"}'.encode('ascii'))
            os.close(descriptor)
            descriptor = None
            break
        except FileExistsError:
            try:
                owner = lock_path.read_text(encoding='ascii').strip().split(':', 1)
                owner_pid = int(owner[0])
                owner_marker = owner[1] if len(owner) > 1 and owner[1] != 'unknown' else None
            except (OSError, ValueError):
                owner_pid = -1
                owner_marker = None
            if _pid_is_alive(owner_pid, owner_marker):
                raise AnalysisAlreadyRunning('SRS analysis is already running. Its saved progress will be reused if you retry after it stops.')
            try:
                lock_path.unlink()
            except FileNotFoundError:
                pass
    else:
        raise AnalysisAlreadyRunning('SRS analysis is already running. Retry after the current request stops.')
    try:
        yield
    finally:
        try:
            lock_path.unlink()
        except FileNotFoundError:
            pass
