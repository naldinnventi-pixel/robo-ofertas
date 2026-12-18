"""Fila durável local; não altera estado.json, não publica por padrão."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import tempfile
import uuid
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

PLATFORMS = ("telegram", "tiktok", "instagram", "facebook", "youtube")
STATES = ("queued", "processing", "submitted", "published", "blocked", "needs_review", "cancelled")
MAX_BYTES = 64 * 1024 * 1024
SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY, platform TEXT NOT NULL, account TEXT NOT NULL,
  digest TEXT NOT NULL, title TEXT NOT NULL, caption TEXT NOT NULL,
  due TEXT NOT NULL, privacy TEXT NOT NULL, made_for_kids INTEGER,
  state TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0,
  remote_id TEXT, detail TEXT, created TEXT NOT NULL, updated TEXT NOT NULL,
  UNIQUE(platform, account, digest)
);
CREATE INDEX IF NOT EXISTS due_jobs ON jobs(state, due);
CREATE TABLE IF NOT EXISTS offer_jobs (
  job_id TEXT PRIMARY KEY, platform TEXT NOT NULL, account TEXT NOT NULL,
  source_key TEXT NOT NULL, expires_at TEXT NOT NULL,
  UNIQUE(platform,account,source_key), FOREIGN KEY(job_id) REFERENCES jobs(id)
);
CREATE TABLE IF NOT EXISTS offer_verifications (
  job_id TEXT PRIMARY KEY, record TEXT NOT NULL,
  FOREIGN KEY(job_id) REFERENCES jobs(id)
);
CREATE TABLE IF NOT EXISTS events (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL,
  occurred TEXT NOT NULL, state TEXT NOT NULL, detail TEXT NOT NULL,
  FOREIGN KEY(job_id) REFERENCES jobs(id)
);
"""


def utc(value=None):
    if value is None:
        value = datetime.now(timezone.utc)
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("Informe o fuso no horário, por exemplo 2026-12-18T19:00:00-03:00.")
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def target(value):
    platform, sep, account = value.partition(":")
    platform, account = platform.lower(), account.upper()
    if not sep or platform not in PLATFORMS or not re.fullmatch(r"[A-Z0-9_]{1,40}", account):
        raise ValueError("Destino inválido; use plataforma:CONTA, por ex. youtube:RATEC.")
    return platform, account


def file_hash(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


class Queue:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.media = self.root / "media"
        self.media.mkdir(exist_ok=True)
        self.db = self.root / "queue.sqlite3"
        with self.connect() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.db, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _event(db, job_id, state, detail, now):
        db.execute("INSERT INTO events(job_id, occurred, state, detail) VALUES (?,?,?,?)",
                   (job_id, now, state, detail))

    def enqueue(self, video, title, caption, destinations, due, *, rights_confirmed,
                privacy="private", made_for_kids=None, source_key=None, expires_at=None, verification=None):
        if rights_confirmed is not True:
            raise ValueError("Confirme que tem direitos de uso do vídeo, imagem e áudio.")
        if privacy not in ("private", "public"):
            raise ValueError("Visibilidade inválida.")
        if not isinstance(title, str) or not title.strip() or len(title) > 100:
            raise ValueError("Título precisa ter entre 1 e 100 caracteres.")
        if not isinstance(caption, str) or len(caption) > 2200:
            raise ValueError("Legenda precisa ter até 2200 caracteres.")
        destinations = sorted(set(target(x) for x in destinations))
        if not destinations:
            raise ValueError("Escolha ao menos um destino.")
        if made_for_kids is not None and type(made_for_kids) is not bool:
            raise ValueError("Classificação infantil inválida.")
        if any(p == "youtube" for p, _ in destinations) and made_for_kids is None:
            raise ValueError("Classifique o público do vídeo do YouTube (infantil: sim/não).")
        due, now = utc(due), utc()
        if (source_key is None) != (expires_at is None):
            raise ValueError("Oferta requer chave de origem e validade juntas.")
        if source_key is not None:
            if not re.fullmatch(r"[a-f0-9]{64}", source_key):
                raise ValueError("Chave de oferta inválida.")
            expires_at = utc(expires_at)
            if expires_at <= max(due, now):
                raise ValueError("A oferta expira antes do envio.")
        if verification is not None:
            if not source_key or not isinstance(verification,dict) or set(verification)!={"store","item_id","title","link","price","old_price"}:
                raise ValueError("Registro de conferência inválido.")
            if any(not isinstance(verification[k],str) or not verification[k] or len(verification[k])>1024
                   for k in ("store","item_id","title","link","price")):
                raise ValueError("Registro de conferência inválido.")
            if verification["old_price"] is not None and (not isinstance(verification["old_price"],str) or len(verification["old_price"])>30):
                raise ValueError("Preço de referência inválido.")
        src = Path(video).resolve()
        if src.suffix.lower() != ".mp4" or not src.is_file() or not 0 < src.stat().st_size <= MAX_BYTES:
            raise ValueError("Use MP4 local de até 64 MiB.")
        # Copiar um snapshot antes de calcular o hash, evitando alteração posterior da origem.
        with tempfile.NamedTemporaryFile(dir=self.media, suffix=".tmp", delete=False) as fd:
            tmp = Path(fd.name)
        try:
            with tmp.open("wb") as fd, src.open("rb") as f:
                remaining = MAX_BYTES + 1
                while remaining:
                    chunk = f.read(min(1024 * 1024, remaining))
                    if not chunk:
                        break
                    fd.write(chunk)
                    remaining -= len(chunk)
            if not 0 < tmp.stat().st_size <= MAX_BYTES:
                raise ValueError("Tamanho do vídeo mudou durante a cópia.")
            digest = file_hash(tmp)
            path = self.media / (digest + ".mp4")
            if path.exists():
                if file_hash(path) != digest:
                    raise ValueError("Arquivo de mídia existente está corrompido.")
            else:
                tmp.replace(path)
            results = []
            with self.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                for platform, account in destinations:
                    old = None
                    if source_key:
                        old = db.execute("SELECT job_id AS id FROM offer_jobs WHERE platform=? AND account=? AND source_key=?",
                                         (platform,account,source_key)).fetchone()
                    if not old:
                        old = db.execute("SELECT id FROM jobs WHERE platform=? AND account=? AND digest=?",
                                         (platform, account, digest)).fetchone()
                    if old:
                        results.append({"id": old["id"], "platform": platform, "account": account, "created": False})
                        continue
                    jid = uuid.uuid4().hex
                    db.execute(
                        """INSERT INTO jobs(id,platform,account,digest,title,caption,due,privacy,made_for_kids,
                            created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                        (jid, platform, account, digest, title, caption, due, privacy,
                         None if made_for_kids is None else int(made_for_kids), now, now))
                    if source_key:
                        db.execute("INSERT INTO offer_jobs VALUES(?,?,?,?,?)",
                                   (jid,platform,account,source_key,expires_at))
                    if verification is not None:
                        db.execute("INSERT INTO offer_verifications VALUES(?,?)",
                                   (jid,json.dumps(verification,ensure_ascii=True,separators=(",",":"))))
                    self._event(db, jid, "queued", "scheduled", now)
                    results.append({"id": jid, "platform": platform, "account": account, "created": True})
            return results
        finally:
            tmp.unlink(missing_ok=True)

    def existing_offer(self, source_key, destination):
        platform, account = target(destination)
        with self.connect() as db:
            row = db.execute("SELECT job_id FROM offer_jobs WHERE platform=? AND account=? AND source_key=?",
                             (platform,account,source_key)).fetchone()
            return row[0] if row else None

    def offer_expiry(self, jid):
        with self.connect() as db:
            row = db.execute("SELECT expires_at FROM offer_jobs WHERE job_id=?", (jid,)).fetchone()
            return row[0] if row else None

    def offer_verification(self, jid):
        with self.connect() as db:
            row = db.execute("SELECT record FROM offer_verifications WHERE job_id=?", (jid,)).fetchone()
            return json.loads(row[0]) if row else None

    def list(self, state=None, limit=100):
        if state is not None and state not in STATES:
            raise ValueError("Estado inválido.")
        with self.connect() as db:
            query = "SELECT * FROM jobs"
            args = []
            if state:
                query += " WHERE state=?"
                args.append(state)
            query += " ORDER BY due,id LIMIT ?"
            args.append(max(1, min(limit, 500)))
            return [dict(row) for row in db.execute(query, args)]

    def counts(self):
        with self.connect() as db:
            return {row["state"]: row["n"] for row in db.execute("SELECT state,COUNT(*) n FROM jobs GROUP BY state")}

    def due(self, now=None, limit=100):
        with self.connect() as db:
            return [dict(row) for row in db.execute(
                "SELECT * FROM jobs WHERE state='queued' AND due<=? ORDER BY due,id LIMIT ?",
                (utc(now), max(1, min(limit, 500))))]

    def claim(self, jid, now=None):
        now = utc(now)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            changed = db.execute("UPDATE jobs SET state='processing',attempts=attempts+1,updated=? "
                                 "WHERE id=? AND state='queued' AND due<=?", (now, jid, now)).rowcount
            if not changed:
                return None
            self._event(db, jid, "processing", "claimed", now)
            return dict(db.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone())

    def complete(self, jid, state, detail, remote_id=None):
        if state not in ("submitted", "published", "blocked", "needs_review"):
            raise ValueError("Estado final inválido.")
        now = utc()
        with self.connect() as db:
            changed = db.execute("UPDATE jobs SET state=?,detail=?,remote_id=?,updated=? "
                                 "WHERE id=? AND state='processing'", (state, detail, remote_id, now, jid)).rowcount
            if not changed:
                raise ValueError("Tarefa não está em processamento.")
            self._event(db, jid, state, detail, now)

    def cancel(self, jid):
        now = utc()
        with self.connect() as db:
            if not db.execute("UPDATE jobs SET state='cancelled',updated=? WHERE id=? AND state IN ('queued','blocked')",
                              (now, jid)).rowcount:
                raise ValueError("Só é possível cancelar tarefas na fila ou bloqueadas.")
            self._event(db, jid, "cancelled", "cancelled", now)

    def retry_blocked(self, jid):
        now = utc()
        expiry = self.offer_expiry(jid)
        if expiry and expiry <= now:
            raise ValueError("Oferta vencida não pode ser retomada; confira preço e condições.")
        with self.connect() as db:
            if not db.execute("UPDATE jobs SET state='queued',detail=NULL,updated=? WHERE id=? AND state='blocked'",
                              (now, jid)).rowcount:
                raise ValueError("Só tarefas bloqueadas antes do envio podem ser retomadas automaticamente.")
            self._event(db, jid, "queued", "requeued_after_configuration", now)

    def recover(self, older_than_hours=2, now=None):
        if older_than_hours < 2:
            raise ValueError("Recuperação requer pelo menos duas horas.")
        now = utc(now)
        before = utc(datetime.fromisoformat(now) - timedelta(hours=older_than_hours))
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            ids = [r[0] for r in db.execute("SELECT id FROM jobs WHERE state='processing' AND updated<=?", (before,))]
            for jid in ids:
                db.execute("UPDATE jobs SET state='needs_review',detail='interrupted',updated=? WHERE id=?", (now, jid))
                self._event(db, jid, "needs_review", "interrupted", now)
            return len(ids)

    def video(self, job):
        digest = job["digest"]
        if not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise ValueError("Hash inválido.")
        path = self.media / (digest + ".mp4")
        if not path.is_file() or path.stat().st_size > MAX_BYTES or file_hash(path) != digest:
            raise ValueError("Snapshot de vídeo ausente ou alterado.")
        return path

    def backup(self, destination):
        # Backup completo e consistente: banco SQLite + mídia referenciada, sem tokens.
        destination = Path(destination).resolve()
        if destination == self.root or self.root in destination.parents or destination.exists():
            raise ValueError("Escolha um diretório de backup novo, fora da fila.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        temp = Path(tempfile.mkdtemp(prefix=".ratec-backup-", dir=destination.parent))
        try:
            with self.connect() as source:
                with closing(sqlite3.connect(temp / "queue.sqlite3")) as dest:
                    source.backup(dest)
                    digests = [r[0] for r in dest.execute("SELECT DISTINCT digest FROM jobs")]
            (temp / "media").mkdir()
            for digest in digests:
                path = self.video({"digest": digest})
                shutil.copy2(path, temp / "media" / path.name)
            temp.rename(destination)
        finally:
            if temp.exists():
                shutil.rmtree(temp)
        return destination
