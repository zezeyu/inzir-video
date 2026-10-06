import json
import os
import sqlite3
import warnings
from pathlib import Path
from uuid import uuid4

from loguru import logger

from app.models.local_library import (
    LocalAsset,
    LocalAssetDraft,
    LocalWork,
    LocalWorkDraft,
    MerchantProfile,
    MerchantProfileDraft,
    utc_now_iso,
)
from app.services.material_upload import (
    SUPPORTED_IMAGE_EXTENSIONS,
    SUPPORTED_VIDEO_EXTENSIONS,
)
from app.utils import utils


def default_database_path() -> Path:
    configured_path = str(os.environ.get("INZIR_LOCAL_LIBRARY_PATH", "") or "").strip()
    if configured_path:
        return Path(configured_path).expanduser().resolve()
    return Path(utils.storage_dir("library", create=True)) / "inzir-video.db"


def build_merchant_script_requirements(profile: MerchantProfile | None) -> str:
    """把商家档案转换为可审计的文案事实约束。"""
    if profile is None:
        return ""

    facts = [
        ("商家名称", profile.name),
        ("所在行业", profile.industry),
        ("所在城市", profile.city),
        ("主营业务", profile.main_business),
        ("目标客户", profile.target_customer),
        ("核心卖点", "、".join(profile.selling_points)),
        ("品牌语气", profile.brand_tone),
        ("行动引导", profile.default_cta),
        ("联系方式", profile.contact),
    ]
    lines = [f"- {label}：{value}" for label, value in facts if value]
    if not lines:
        return ""
    return (
        "请严格基于以下商家档案创作文案，不要编造未提供的价格、案例、资质或承诺：\n"
        + "\n".join(lines)
    )


def combine_script_requirements(
    profile: MerchantProfile | None,
    custom_requirements: str,
    max_length: int,
) -> str:
    sections = [
        build_merchant_script_requirements(profile),
        str(custom_requirements or "").strip(),
    ]
    return "\n\n".join(section for section in sections if section)[:max_length]


class LocalLibrary:
    """客户端本地业务数据仓库。

    每次操作使用独立连接，兼容 Streamlit 后台任务和未来本地 API 的多线程访问。
    Provider Key 与平台 Token 不得存入此数据库。
    """

    def __init__(self, database_path: str | Path | None = None):
        self.database_path = Path(database_path or default_database_path()).resolve()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS merchant_profiles (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    industry TEXT NOT NULL DEFAULT '',
                    city TEXT NOT NULL DEFAULT '',
                    main_business TEXT NOT NULL DEFAULT '',
                    target_customer TEXT NOT NULL DEFAULT '',
                    selling_points_json TEXT NOT NULL DEFAULT '[]',
                    brand_tone TEXT NOT NULL DEFAULT '',
                    default_cta TEXT NOT NULL DEFAULT '',
                    contact TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS local_assets (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    kind TEXT NOT NULL CHECK(kind IN ('video', 'image', 'audio')),
                    file_path TEXT NOT NULL UNIQUE,
                    merchant_profile_id TEXT,
                    tags_json TEXT NOT NULL DEFAULT '[]',
                    source_type TEXT NOT NULL DEFAULT 'local',
                    source_url TEXT NOT NULL DEFAULT '',
                    license_note TEXT NOT NULL DEFAULT '',
                    size_bytes INTEGER NOT NULL DEFAULT 0,
                    modified_at_ns INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(merchant_profile_id)
                        REFERENCES merchant_profiles(id) ON DELETE SET NULL
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_local_assets_profile_updated
                ON local_assets(merchant_profile_id, updated_at DESC)
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_merchant_profiles_updated_at
                ON merchant_profiles(updated_at DESC)
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS local_works (
                    id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    version_index INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    video_path TEXT NOT NULL UNIQUE,
                    merchant_profile_id TEXT,
                    script TEXT NOT NULL DEFAULT '',
                    params_json TEXT NOT NULL DEFAULT '{}',
                    size_bytes INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(task_id, version_index),
                    FOREIGN KEY(merchant_profile_id)
                        REFERENCES merchant_profiles(id) ON DELETE SET NULL
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_local_works_profile_updated
                ON local_works(merchant_profile_id, updated_at DESC)
                """
            )

    @staticmethod
    def _row_to_profile(row: sqlite3.Row) -> MerchantProfile:
        try:
            selling_points = json.loads(row["selling_points_json"])
        except (TypeError, ValueError, json.JSONDecodeError):
            selling_points = []
        return MerchantProfile(
            id=row["id"],
            name=row["name"],
            industry=row["industry"],
            city=row["city"],
            main_business=row["main_business"],
            target_customer=row["target_customer"],
            selling_points=selling_points,
            brand_tone=row["brand_tone"],
            default_cta=row["default_cta"],
            contact=row["contact"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def create_merchant_profile(
        self, draft: MerchantProfileDraft | dict
    ) -> MerchantProfile:
        draft = MerchantProfileDraft.model_validate(draft)
        profile = MerchantProfile(**draft.model_dump())
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO merchant_profiles (
                    id, name, industry, city, main_business, target_customer,
                    selling_points_json, brand_tone, default_cta, contact,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    profile.id,
                    profile.name,
                    profile.industry,
                    profile.city,
                    profile.main_business,
                    profile.target_customer,
                    json.dumps(profile.selling_points, ensure_ascii=False),
                    profile.brand_tone,
                    profile.default_cta,
                    profile.contact,
                    profile.created_at,
                    profile.updated_at,
                ),
            )
        return profile

    def get_merchant_profile(self, profile_id: str) -> MerchantProfile | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM merchant_profiles WHERE id = ?", (profile_id,)
            ).fetchone()
        return self._row_to_profile(row) if row else None

    def list_merchant_profiles(self) -> list[MerchantProfile]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM merchant_profiles
                ORDER BY updated_at DESC, name COLLATE NOCASE, id
                """
            ).fetchall()
        return [self._row_to_profile(row) for row in rows]

    def update_merchant_profile(
        self, profile_id: str, draft: MerchantProfileDraft | dict
    ) -> MerchantProfile | None:
        draft = MerchantProfileDraft.model_validate(draft)
        current = self.get_merchant_profile(profile_id)
        if current is None:
            return None

        updated = MerchantProfile(
            id=current.id,
            created_at=current.created_at,
            updated_at=utc_now_iso(),
            **draft.model_dump(),
        )
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE merchant_profiles SET
                    name = ?, industry = ?, city = ?, main_business = ?,
                    target_customer = ?, selling_points_json = ?, brand_tone = ?,
                    default_cta = ?, contact = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    updated.name,
                    updated.industry,
                    updated.city,
                    updated.main_business,
                    updated.target_customer,
                    json.dumps(updated.selling_points, ensure_ascii=False),
                    updated.brand_tone,
                    updated.default_cta,
                    updated.contact,
                    updated.updated_at,
                    updated.id,
                ),
            )
        return updated

    def delete_merchant_profile(self, profile_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM merchant_profiles WHERE id = ?", (profile_id,)
            )
        return cursor.rowcount > 0

    @staticmethod
    def _asset_kind(file_path: Path) -> str:
        extension = file_path.suffix.lower()
        if extension in SUPPORTED_VIDEO_EXTENSIONS:
            return "video"
        if extension in SUPPORTED_IMAGE_EXTENSIONS:
            return "image"
        if extension in {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}:
            return "audio"
        raise ValueError("unsupported asset format")

    @staticmethod
    def _row_to_asset(row: sqlite3.Row) -> LocalAsset:
        path = Path(row["file_path"])
        try:
            tags = json.loads(row["tags_json"])
        except (TypeError, ValueError, json.JSONDecodeError):
            tags = []
        return LocalAsset(
            id=row["id"],
            name=row["name"],
            kind=row["kind"],
            file_path=str(path),
            merchant_profile_id=row["merchant_profile_id"],
            tags=tags,
            source_type=row["source_type"],
            source_url=row["source_url"],
            license_note=row["license_note"],
            size_bytes=row["size_bytes"],
            modified_at_ns=row["modified_at_ns"],
            is_available=path.is_file(),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def add_local_asset(self, draft: LocalAssetDraft | dict) -> LocalAsset:
        draft = LocalAssetDraft.model_validate(draft)
        file_path = Path(draft.file_path).expanduser().resolve()
        if not file_path.is_file():
            raise ValueError("asset file does not exist")
        if draft.merchant_profile_id and not self.get_merchant_profile(
            draft.merchant_profile_id
        ):
            raise ValueError("merchant profile does not exist")

        stat = file_path.stat()
        now = utc_now_iso()
        asset = LocalAsset(
            name=draft.name or file_path.name,
            kind=self._asset_kind(file_path),
            file_path=str(file_path),
            merchant_profile_id=draft.merchant_profile_id,
            tags=draft.tags,
            source_type=draft.source_type,
            source_url=draft.source_url,
            license_note=draft.license_note,
            size_bytes=stat.st_size,
            modified_at_ns=stat.st_mtime_ns,
            created_at=now,
            updated_at=now,
        )
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    INSERT INTO local_assets (
                        id, name, kind, file_path, merchant_profile_id, tags_json,
                        source_type, source_url, license_note, size_bytes,
                        modified_at_ns, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        asset.id,
                        asset.name,
                        asset.kind,
                        asset.file_path,
                        asset.merchant_profile_id,
                        json.dumps(asset.tags, ensure_ascii=False),
                        asset.source_type,
                        asset.source_url,
                        asset.license_note,
                        asset.size_bytes,
                        asset.modified_at_ns,
                        asset.created_at,
                        asset.updated_at,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            if "file_path" in str(exc):
                raise ValueError("asset file is already indexed") from exc
            raise
        return asset

    def get_local_asset(self, asset_id: str) -> LocalAsset | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM local_assets WHERE id = ?", (asset_id,)
            ).fetchone()
        return self._row_to_asset(row) if row else None

    def list_local_assets(
        self,
        *,
        merchant_profile_id: str | None = None,
        kind: str | None = None,
        include_unassigned: bool = False,
    ) -> list[LocalAsset]:
        conditions = []
        values: list[str] = []
        if merchant_profile_id:
            if include_unassigned:
                conditions.append(
                    "(merchant_profile_id = ? OR merchant_profile_id IS NULL)"
                )
            else:
                conditions.append("merchant_profile_id = ?")
            values.append(merchant_profile_id)
        if kind:
            if kind not in {"video", "image", "audio"}:
                raise ValueError("unsupported asset kind")
            conditions.append("kind = ?")
            values.append(kind)
        where_clause = f" WHERE {' AND '.join(conditions)}" if conditions else ""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM local_assets"
                + where_clause
                + " ORDER BY updated_at DESC, name COLLATE NOCASE, id",
                values,
            ).fetchall()
        return [self._row_to_asset(row) for row in rows]

    def remove_local_asset(self, asset_id: str) -> bool:
        """只移除素材索引，不删除用户磁盘上的原始文件。"""
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM local_assets WHERE id = ?", (asset_id,)
            )
        return cursor.rowcount > 0

    @staticmethod
    def _row_to_work(row: sqlite3.Row) -> LocalWork:
        video_path = Path(row["video_path"])
        try:
            params = json.loads(row["params_json"])
        except (TypeError, ValueError, json.JSONDecodeError):
            params = {}
        if not isinstance(params, dict):
            params = {}
        return LocalWork(
            id=row["id"],
            task_id=row["task_id"],
            version_index=row["version_index"],
            title=row["title"],
            video_path=str(video_path),
            merchant_profile_id=row["merchant_profile_id"],
            script=row["script"],
            params=params,
            is_available=video_path.is_file(),
            size_bytes=row["size_bytes"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def upsert_local_work(self, draft: LocalWorkDraft | dict) -> LocalWork:
        """按任务和版本幂等写入成片，不复制视频文件。"""
        draft = LocalWorkDraft.model_validate(draft)
        video_path = Path(draft.video_path).expanduser().resolve()
        if not video_path.is_file():
            raise ValueError("work video file does not exist")
        if video_path.suffix.lower() != ".mp4":
            raise ValueError("unsupported work video format")
        if draft.merchant_profile_id and not self.get_merchant_profile(
            draft.merchant_profile_id
        ):
            raise ValueError("merchant profile does not exist")

        existing = None
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM local_works WHERE task_id = ? AND version_index = ?",
                (draft.task_id, draft.version_index),
            ).fetchone()
            existing = self._row_to_work(row) if row else None

        now = utc_now_iso()
        work = LocalWork(
            id=existing.id if existing else str(uuid4()),
            task_id=draft.task_id,
            version_index=draft.version_index,
            title=draft.title or video_path.stem,
            video_path=str(video_path),
            merchant_profile_id=draft.merchant_profile_id,
            script=draft.script,
            params=draft.params,
            size_bytes=video_path.stat().st_size,
            created_at=existing.created_at if existing else now,
            updated_at=now,
        )
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    INSERT INTO local_works (
                        id, task_id, version_index, title, video_path,
                        merchant_profile_id, script, params_json, size_bytes,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(task_id, version_index) DO UPDATE SET
                        title = excluded.title,
                        video_path = excluded.video_path,
                        merchant_profile_id = excluded.merchant_profile_id,
                        script = excluded.script,
                        params_json = excluded.params_json,
                        size_bytes = excluded.size_bytes,
                        updated_at = excluded.updated_at
                    """,
                    (
                        work.id,
                        work.task_id,
                        work.version_index,
                        work.title,
                        work.video_path,
                        work.merchant_profile_id,
                        work.script,
                        json.dumps(work.params, ensure_ascii=False),
                        work.size_bytes,
                        work.created_at,
                        work.updated_at,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            # 一个成片文件只允许归属一个作品（video_path 唯一）。冲突时统一
            # 转换成 ValueError，调用方按单版本失败跳过而不是中断整批登记。
            raise ValueError("work video file is already indexed") from exc
        return work

    def get_local_work(self, work_id: str) -> LocalWork | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM local_works WHERE id = ?", (work_id,)
            ).fetchone()
        return self._row_to_work(row) if row else None

    def list_local_works(
        self, *, merchant_profile_id: str | None = None
    ) -> list[LocalWork]:
        where_clause = ""
        values: list[str] = []
        if merchant_profile_id:
            where_clause = " WHERE merchant_profile_id = ?"
            values.append(merchant_profile_id)
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM local_works"
                + where_clause
                + " ORDER BY updated_at DESC, task_id DESC, version_index",
                values,
            ).fetchall()
        return [self._row_to_work(row) for row in rows]

    def remove_local_work(self, work_id: str) -> bool:
        """只从作品库移除索引，不删除任务成片。"""
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM local_works WHERE id = ?", (work_id,)
            )
        return cursor.rowcount > 0

    def rename_local_work(self, work_id: str, title: str) -> LocalWork | None:
        """修改作品标题；作品不存在返回 None，标题非法抛 ValueError。"""
        normalized = str(title or "").strip()
        if not normalized:
            raise ValueError("work title must not be empty")
        if len(normalized) > 255:
            raise ValueError("work title is too long")
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE local_works
                SET title = ?, updated_at = ?
                WHERE id = ?
                """,
                (normalized, utc_now_iso(), work_id),
            )
            if cursor.rowcount == 0:
                return None
            row = connection.execute(
                "SELECT * FROM local_works WHERE id = ?", (work_id,)
            ).fetchone()
        return self._row_to_work(row) if row else None


def _work_params_snapshot(params) -> dict:
    """把生成参数转换为可 JSON 持久化的快照，未知对象降级为字符串。"""
    if hasattr(params, "model_dump"):
        # VideoParams 的默认值以原始字符串持有枚举字段，序列化器会输出无害的
        # UserWarning；快照值本身正确，这里静音避免每次生成都污染任务日志。
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            snapshot = params.model_dump(mode="json")
    elif isinstance(params, dict):
        snapshot = dict(params)
    else:
        snapshot = dict(vars(params))
    if not isinstance(snapshot, dict):
        snapshot = {}
    try:
        return json.loads(json.dumps(snapshot, ensure_ascii=False, default=str))
    except (TypeError, ValueError):
        return {}


def record_generated_works(
    *,
    task_id: str,
    params,
    script: str = "",
    video_terms=None,
    video_versions: list[dict] | None = None,
    library: LocalLibrary | None = None,
    social_metadata: dict | None = None,
    script_meta: dict | None = None,
) -> list[LocalWork]:
    """把任务成功生成的每个版本写入作品库（按任务 + 版本幂等）。

    - 只记录 ``state == "complete"`` 且成片文件真实存在的版本；
    - 单个版本被拒绝（文件丢失、商家档案不存在等）只记录警告并继续，
      批量任务的部分成功结果不会丢失；
    - 未产生任何可入库版本时不会打开数据库，避免任务流水线给客户端
      业务库制造空写入；
    - ``social_metadata``（P2 自动标题/话题标签）随参数快照入库，供
      「发出去」页与作品标题直接使用；
    - ``script_meta``（P1 文案变体：本次选定的钩子/结构）随快照入库，
      供下一条视频生成时做历史去重。
    """
    candidates = []
    for position, version in enumerate(video_versions or [], start=1):
        if not isinstance(version, dict):
            continue
        if version.get("state") != "complete":
            continue
        video_path = str(version.get("video") or "").strip()
        if not video_path or not Path(video_path).expanduser().is_file():
            continue
        try:
            version_index = int(version.get("index") or position)
        except (TypeError, ValueError):
            version_index = position
        candidates.append((version_index, video_path))
    if not candidates:
        return []

    snapshot = _work_params_snapshot(params)
    script = str(script or "").strip()
    if script:
        snapshot["video_script"] = script
    if video_terms is not None:
        snapshot["video_terms"] = video_terms
    if isinstance(social_metadata, dict) and social_metadata:
        snapshot["social_metadata"] = social_metadata
    if isinstance(script_meta, dict) and script_meta:
        snapshot["script_meta"] = script_meta
    merchant_profile_id = str(snapshot.get("merchant_profile_id") or "").strip() or None
    # P2 智能决策：任务产物带自动生成的标题时优先展示（比原始主题更像
    # 一条作品的标题），没有生成或为空再回落到视频主题。
    metadata = snapshot.get("social_metadata")
    metadata_title = ""
    if isinstance(metadata, dict):
        metadata_title = str(metadata.get("title") or "").strip()[:255]
    title = metadata_title or str(snapshot.get("video_subject") or "").strip()[:255]

    target = library or LocalLibrary()
    recorded: list[LocalWork] = []
    for version_index, video_path in candidates:
        try:
            work = target.upsert_local_work(
                LocalWorkDraft(
                    task_id=task_id,
                    version_index=max(1, min(100, version_index)),
                    title=title or Path(video_path).stem,
                    video_path=video_path,
                    merchant_profile_id=merchant_profile_id,
                    script=script,
                    params=snapshot,
                )
            )
        except ValueError as exc:
            logger.warning(
                "skip recording generated work: "
                f"task_id={task_id}, version_index={version_index}, "
                f"error={exc}"
            )
            continue
        recorded.append(work)
    return recorded


def build_work_restore_params(work: LocalWork) -> dict | None:
    """把作品参数快照还原成可直接写回创建页的生成参数。

    与历史任务恢复共用 ``VideoParams`` 校验，缺字段或参数损坏时返回
    ``None``，由调用方给出可执行提示。
    """
    from app.models.schema import VideoParams

    params_input = dict(work.params or {})
    if work.script:
        params_input["video_script"] = work.script
    try:
        return VideoParams.model_validate(params_input).model_dump(mode="json")
    except Exception as exc:
        logger.warning(
            f"failed to build work restore params: work_id={work.id}, "
            f"error={type(exc).__name__}, detail={exc}"
        )
        return None


def import_local_folder(
    folder_path: str,
    *,
    library: LocalLibrary,
    merchant_profile_id: str | None = None,
    tags=None,
    license_note: str = "",
    recursive: bool = True,
    limit: int = 500,
) -> dict:
    """把文件夹中的视频/图片批量登记进素材中心。

    只写索引：不移动、不复制、不删除原文件。已登记过的文件自动跳过，
    单个文件被拒绝不影响其余文件导入。返回
    ``{"imported": [...], "skipped": [...], "unsupported": int}``。
    """
    root = Path(str(folder_path or "")).expanduser()
    if not str(folder_path or "").strip() or not root.is_dir():
        raise ValueError("folder does not exist")
    if limit <= 0:
        raise ValueError("limit must be positive")

    supported = set(SUPPORTED_VIDEO_EXTENSIONS) | set(SUPPORTED_IMAGE_EXTENSIONS)
    candidates = root.rglob("*") if recursive else root.glob("*")
    results: dict = {"imported": [], "skipped": [], "unsupported": 0}
    considered = 0
    for entry in sorted(candidates):
        if considered >= limit:
            break
        try:
            if not entry.is_file():
                continue
        except OSError:
            continue
        if entry.suffix.lower() not in supported:
            results["unsupported"] += 1
            continue
        considered += 1
        try:
            asset = library.add_local_asset(
                LocalAssetDraft(
                    name=entry.stem or entry.name,
                    file_path=str(entry),
                    merchant_profile_id=merchant_profile_id,
                    tags=tags or [],
                    source_type="local",
                    license_note=license_note,
                )
            )
        except ValueError as exc:
            # 已登记与单文件被拒绝都按跳过处理，批量导入不因个别文件中断。
            logger.info(f"skip asset during folder import: {entry}, {exc}")
            results["skipped"].append(str(entry))
            continue
        results["imported"].append(asset)
    return results
