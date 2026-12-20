"""Model kontrak skema Pydantic v2 untuk radian-kit (v1.5 / schema_version 1.1).

Mencakup:
1. KitObjectManifest  -> kit-object.yaml (kontrak deklaratif objek lintas stack)
2. ProjectRecipe      -> kit.yaml        (resep proyek target, sinkron 2-arah UI <-> CLI)
3. ProjectLockfile    -> kit.lock.toml   (jejak versi, wiring, dan checksum SHA-256)
4. Stack Wiring Specs -> kontrak wiring per StackAdapter (Django, FastAPI, Flutter, Next.js, Laravel)

Sumber kebenaran skema ada di modul ini; ``schemas/models.py`` hanya me-re-export.
"""

from __future__ import annotations

import copy
import json
import re
import tomllib
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any, Literal

import tomli_w
import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}[a-z0-9]$")
OBJ_REF_RE = re.compile(r"^@[a-z0-9-]+/[a-z0-9-]+(?:@[\dA-Za-z.-]+)?$")
ENV_KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")
SECRET_LIKE_RE = re.compile(
    r"(-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|AKIA[0-9A-Z]{16}"
    r"|sk-[A-Za-z0-9_-]{20,}"
    r"|gh[pousr]_[A-Za-z0-9]{30,}"
    r"|xox[baprs]-[A-Za-z0-9-]{10,}"
    r"|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})"
)
DOTTED_PATH_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*$")
URL_PREFIX_RE = re.compile(r"^(?:[A-Za-z0-9_-]+/)*$")

LOCK_SCHEMA_VERSION = "1.1"

ObjectType = Literal["template", "package", "ui-copy", "command", "utility"]
TrustLevel = Literal["local", "official", "community"]
ActorSource = Literal["ui", "cli", "mcp-agent"]
BuiltInStack = Literal["django", "fastapi", "flutter", "nextjs", "laravel"]


def _validate_safe_rel_path(value: str) -> str:
    """Tolak path absolut atau path traversal (..) sesuai ADR-04 & TC-15."""
    cleaned = value.replace("\\", "/").strip()
    if "\x00" in cleaned:
        raise ValueError("Path tidak boleh berisi karakter NUL.")
    if not cleaned or cleaned.startswith(("/", "~")) or re.match(r"^[A-Za-z]:", cleaned):
        raise ValueError(f"Path harus relatif terhadap root proyek: {value}")
    parts = PurePosixPath(cleaned).parts
    if ".." in parts:
        raise ValueError(f"Path traversal ('..') dilarang demi keamanan: {value}")
    return cleaned


# =============================================================================
# 0. Stack-Specific Wiring Contracts (D-07: StackAdapter)
# =============================================================================

#: Isolated registry Django: bidang wiring -> (file registry, simbol yang dikelola mesin).
DJANGO_REGISTRY: dict[str, tuple[str, str]] = {
    "django_apps": ("config/kit_apps.py", "KIT_INSTALLED_APPS"),
    "url_includes": ("config/kit_urls.py", "KIT_URLPATTERNS"),
    "middleware": ("config/kit_middleware.py", "KIT_MIDDLEWARE"),
}


def _validate_dotted_path(value: str) -> str:
    """Nilai ini ditulis ke file Python registry, jadi hanya identifier bertitik yang lolos."""
    if not DOTTED_PATH_RE.match(value):
        raise ValueError(f"Import path Python tidak valid: {value!r}")
    return value


class UrlIncludeRule(BaseModel):
    prefix: str = Field(..., description="Prefix URL unik, mis. 'audit/'")
    module: str = Field(..., description="Import path urls, mis. 'kit_audit.urls'")

    @field_validator("prefix")
    @classmethod
    def validate_prefix(cls, v: str) -> str:
        if not URL_PREFIX_RE.match(v):
            raise ValueError(f"Prefix URL harus berbentuk 'segmen/' tanpa karakter khusus: {v!r}")
        return v

    @field_validator("module")
    @classmethod
    def validate_module(cls, v: str) -> str:
        return _validate_dotted_path(v)


class DjangoWiringSpec(BaseModel):
    """Wiring Django; hanya boleh dipetakan ke isolated registry (``DJANGO_REGISTRY``).

    - ``django_apps``  -> ``KIT_INSTALLED_APPS`` di ``config/kit_apps.py``
    - ``url_includes`` -> ``KIT_URLPATTERNS``    di ``config/kit_urls.py``
    - ``middleware``   -> ``KIT_MIDDLEWARE``     di ``config/kit_middleware.py``
    """

    django_apps: list[str] = Field(default_factory=list, description="Masuk config/kit_apps.py")
    url_includes: list[UrlIncludeRule] = Field(default_factory=list, description="Masuk config/kit_urls.py")
    middleware: list[str] = Field(default_factory=list, description="Masuk config/kit_middleware.py")

    @field_validator("django_apps", "middleware")
    @classmethod
    def validate_dotted_entries(cls, values: list[str]) -> list[str]:
        return [_validate_dotted_path(v) for v in values]

    @model_validator(mode="after")
    def reject_duplicates(self) -> DjangoWiringSpec:
        prefixes = [rule.prefix for rule in self.url_includes]
        if len(prefixes) != len(set(prefixes)):
            raise ValueError("Prefix URL ganda dalam satu wiring.")
        for name in ("django_apps", "middleware"):
            items = getattr(self, name)
            if len(items) != len(set(items)):
                raise ValueError(f"Entri ganda pada wiring {name}.")
        return self


FASTAPI_REGISTRY_PATH = "app/kit_registry.py"
FASTAPI_REGISTRY: dict[str, str] = {
    "routers": "KIT_ROUTERS",
    "middlewares": "KIT_MIDDLEWARES",
    "lifespan_hooks": "KIT_LIFESPAN_HOOKS",
}
API_PREFIX_RE = re.compile(r"^(?:/[A-Za-z0-9_-]+)*$")
IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class FastApiRouterRule(BaseModel):
    module: str = Field(..., description="Import path modul router, mis. 'app.kit.audit.router'")
    symbol: str = Field(default="router", description="Nama simbol APIRouter")
    prefix: str = Field(default="", description="Prefix path opsional, mis. '/api/v1/audit'")

    @field_validator("module")
    @classmethod
    def validate_module(cls, v: str) -> str:
        return _validate_dotted_path(v)

    @field_validator("symbol")
    @classmethod
    def validate_symbol(cls, v: str) -> str:
        if not IDENTIFIER_RE.match(v):
            raise ValueError(f"Nama simbol router tidak valid: {v!r}")
        return v

    @field_validator("prefix")
    @classmethod
    def validate_prefix(cls, v: str) -> str:
        if not API_PREFIX_RE.match(v):
            raise ValueError(f"Prefix API harus berbentuk '/segmen' tanpa karakter khusus: {v!r}")
        return v


class FastApiWiringSpec(BaseModel):
    """Wiring FastAPI; hanya boleh dipetakan ke ``app/kit_registry.py`` (``FASTAPI_REGISTRY``).

    Registry hanya berisi *string* import path; ``app/kit_loader.py`` milik template yang memuatnya saat start.
    - ``routers``        -> ``KIT_ROUTERS``        (modul, simbol, prefix)
    - ``middlewares``    -> ``KIT_MIDDLEWARES``    (path kelas middleware ASGI)
    - ``lifespan_hooks`` -> ``KIT_LIFESPAN_HOOKS`` (path fungsi ``async def hook(app)``)
    """

    routers: list[FastApiRouterRule] = Field(default_factory=list, description="Masuk app/kit_registry.py")
    middlewares: list[str] = Field(default_factory=list)
    lifespan_hooks: list[str] = Field(default_factory=list)

    @field_validator("middlewares", "lifespan_hooks")
    @classmethod
    def validate_dotted_entries(cls, values: list[str]) -> list[str]:
        return [_validate_dotted_path(v) for v in values]

    @model_validator(mode="after")
    def reject_duplicates(self) -> FastApiWiringSpec:
        keys = [(r.prefix, r.module, r.symbol) for r in self.routers]
        if len(keys) != len(set(keys)):
            raise ValueError("Router ganda dalam satu wiring.")
        for name in ("middlewares", "lifespan_hooks"):
            items = getattr(self, name)
            if len(items) != len(set(items)):
                raise ValueError(f"Entri ganda pada {name}.")
        return self


FLUTTER_ROUTES_PATH = "lib/kit/kit_routes.dart"
FLUTTER_PROVIDERS_PATH = "lib/kit/kit_providers.dart"
# Nama paket boleh berupa placeholder ``[[ param ]]`` di manifest; planner menggantinya sebelum wiring dipakai.
DART_IMPORT_RE = re.compile(r"^package:(?:[a-z_][a-z0-9_]*|\[\[ ?[a-z][a-z0-9_]* ?\]\])(?:/[A-Za-z0-9_.-]+)+\.dart$")
DART_ROUTE_RE = re.compile(
    r"^/(?:[A-Za-z0-9_-]+|:[A-Za-z_][A-Za-z0-9_]*)?(?:/(?:[A-Za-z0-9_-]+|:[A-Za-z_][A-Za-z0-9_]*))*$"
)
DART_CLASS_RE = re.compile(r"^[A-Z][A-Za-z0-9_]*$")


def _validate_dart_import(value: str) -> str:
    if not DART_IMPORT_RE.match(value):
        raise ValueError(f"Import URI Dart harus berbentuk 'package:nama/jalur.dart': {value!r}")
    return value


class FlutterRouteRule(BaseModel):
    path: str = Field(..., description="Route path GoRouter, mis. '/settings'")
    import_uri: str = Field(..., description="Import URI Dart, mis. 'package:app/features/settings/...'")
    builder: str = Field(..., description="Nama kelas Widget screen (konstruktor const tanpa argumen wajib)")

    @field_validator("path")
    @classmethod
    def validate_path(cls, v: str) -> str:
        if not DART_ROUTE_RE.match(v) or "//" in v:
            raise ValueError(f"Route path tidak valid: {v!r}")
        return v

    @field_validator("import_uri")
    @classmethod
    def validate_import_uri(cls, v: str) -> str:
        return _validate_dart_import(v)

    @field_validator("builder")
    @classmethod
    def validate_builder(cls, v: str) -> str:
        if not DART_CLASS_RE.match(v):
            raise ValueError(f"Nama kelas screen harus PascalCase: {v!r}")
        return v


class FlutterProviderRule(BaseModel):
    import_uri: str
    symbol: str = Field(..., description="Nama provider Riverpod yang diinisialisasi saat aplikasi start")

    @field_validator("import_uri")
    @classmethod
    def validate_import_uri(cls, v: str) -> str:
        return _validate_dart_import(v)

    @field_validator("symbol")
    @classmethod
    def validate_symbol(cls, v: str) -> str:
        if not IDENTIFIER_RE.match(v):
            raise ValueError(f"Nama provider tidak valid: {v!r}")
        return v


class FlutterWiringSpec(BaseModel):
    """Wiring Flutter; hanya boleh dipetakan ke ``lib/kit/kit_routes.dart`` dan ``lib/kit/kit_providers.dart``.

    - ``routes``    -> ``kitRoutes`` (daftar ``GoRoute``; dimuat ``core/router/app_router.dart``)
    - ``providers`` -> ``kitProviders`` (penginisialisasi ``(ref) => ref.watch(provider)``, dijalankan ``app.dart``)
    """

    routes: list[FlutterRouteRule] = Field(default_factory=list, description="Masuk lib/kit/kit_routes.dart")
    providers: list[FlutterProviderRule] = Field(default_factory=list, description="Masuk lib/kit/kit_providers.dart")

    @model_validator(mode="after")
    def reject_duplicates(self) -> FlutterWiringSpec:
        paths = [r.path for r in self.routes]
        if len(paths) != len(set(paths)):
            raise ValueError("Route path ganda dalam satu wiring.")
        symbols = [p.symbol for p in self.providers]
        if len(symbols) != len(set(symbols)):
            raise ValueError("Provider ganda dalam satu wiring.")
        return self


class NextJsProviderRule(BaseModel):
    import_path: str = Field(..., description="Path import alias, mis. '@/kit/theme/ThemeProvider'")
    component: str = Field(..., description="Nama komponen React provider")


class NextJsNavItemRule(BaseModel):
    label: str
    href: str


class NextJsWiringSpec(BaseModel):
    providers: list[NextJsProviderRule] = Field(default_factory=list, description="Masuk src/kit/registry.ts")
    nav_items: list[NextJsNavItemRule] = Field(default_factory=list)
    route_groups: list[str] = Field(default_factory=list)


class LaravelWiringSpec(BaseModel):
    service_providers: list[str] = Field(default_factory=list, description="Masuk bootstrap/kit_providers.php")
    route_files: list[str] = Field(default_factory=list, description="Masuk routes/kit.php")
    middleware_aliases: dict[str, str] = Field(default_factory=dict)

    @field_validator("route_files")
    @classmethod
    def validate_route_files(cls, values: list[str]) -> list[str]:
        return [_validate_safe_rel_path(v) for v in values]


# Berkas registry terisolasi yang ditulis radian-kit per stack; tidak boleh ditulis objek (planner/validator).
MANAGED_REGISTRY_FILES: tuple[str, ...] = (
    *(path for path, _ in DJANGO_REGISTRY.values()),
    FASTAPI_REGISTRY_PATH,
    FLUTTER_ROUTES_PATH,
    FLUTTER_PROVIDERS_PATH,
)

ADAPTER_WIRING_SCHEMAS: dict[str, type[BaseModel]] = {
    "django": DjangoWiringSpec,
    "fastapi": FastApiWiringSpec,
    "flutter": FlutterWiringSpec,
    "nextjs": NextJsWiringSpec,
    "laravel": LaravelWiringSpec,
}


# =============================================================================
# 1. kit-object.yaml — Kontrak Deklaratif Objek di Workspace (Stack-Agnostic)
# =============================================================================


class ObjectMeta(BaseModel):
    title: str = Field(..., min_length=2, max_length=80, description="Nama ramah manusia di kartu UI")
    summary: str = Field(..., min_length=10, max_length=240, description="Penjelasan bebas jargon")
    category: str = Field(..., description="Kategori tampilan (mis. Autentikasi, UI, Audit)")
    author: str = Field(..., min_length=2, max_length=80)
    license: str = Field(default="MIT", description="SPDX license identifier")
    tags: list[str] = Field(default_factory=list)


class CompatibilitySpec(BaseModel):
    stack: str = Field(
        default="django",
        pattern=r"^[a-z][a-z0-9-]{1,30}$",
        description="Target StackAdapter, mis. django, fastapi, flutter, nextjs, laravel",
    )
    runtime: dict[str, str] = Field(
        default_factory=lambda: {"python": ">=3.12", "django": ">=5.2,<7.0"},
        description="Syarat versi runtime/framework, mis. {'dart': '>=3.6', 'flutter': '>=3.27'}",
    )
    stack_tags: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def migrate_v1_django_fields(cls, data: Any) -> Any:
        """Dukungan kompatibilitas mundur bagi manifest v1.0 (python/django top-level)."""
        if isinstance(data, dict) and "runtime" not in data:
            legacy_runtime: dict[str, str] = {}
            for key in ("python", "django"):
                if key in data:
                    legacy_runtime[key] = data.pop(key)
            if legacy_runtime:
                data["runtime"] = legacy_runtime
        return data


class ParameterSpec(BaseModel):
    name: str = Field(..., pattern=r"^[a-z][a-z0-9_]{1,40}$")
    label: str = Field(..., description="Label ramah manusia di form Inspektor UI")
    type: Literal["string", "bool", "int", "choice"] = "string"
    required: bool = False
    default: Any = None
    choices: list[str] = Field(default_factory=list)
    help_text: str = ""

    @model_validator(mode="after")
    def check_choices(self) -> ParameterSpec:
        if self.type == "choice" and not self.choices:
            raise ValueError(f"Parameter '{self.name}' bertipe choice wajib memiliki choices.")
        return self


class CopyFileRule(BaseModel):
    src: str
    dest: str

    @field_validator("src", "dest")
    @classmethod
    def validate_paths(cls, v: str) -> str:
        return _validate_safe_rel_path(v)


class EnvVarContract(BaseModel):
    key: str
    description: str
    required: bool = True
    example: str = Field(default="", description="Contoh aman non-rahasia, mis. 'http://localhost:6379/0'")

    @field_validator("key")
    @classmethod
    def validate_key(cls, v: str) -> str:
        if not ENV_KEY_RE.match(v):
            raise ValueError(f"Nama env key harus HURUF_BESAR_SNAKE_CASE: {v}")
        return v

    @field_validator("example", "description")
    @classmethod
    def reject_secret_values(cls, v: str) -> str:
        if v and SECRET_LIKE_RE.search(v):
            raise ValueError("env_contract tidak boleh berisi kunci/rahasia asli.")
        return v


class InstallSpec(BaseModel):
    copier_source: str | None = None
    packages: list[str] = Field(default_factory=list, description="Daftar paket runtime untuk package manager stack")
    dev_packages: list[str] = Field(
        default_factory=list, description="Daftar paket dev/test untuk package manager stack"
    )
    copy_files: list[CopyFileRule] = Field(default_factory=list)
    wiring: dict[str, Any] = Field(default_factory=dict, description="Konfigurasi wiring yang divalidasi StackAdapter")
    env_contract: list[EnvVarContract] = Field(default_factory=list)
    hooks_policy: Literal["forbidden", "explicit-approval"] = "forbidden"
    has_migrations: bool = Field(
        default=False,
        description="True bila objek membawa migrasi DB; installer tidak boleh menjalankan migrate diam-diam",
    )

    @model_validator(mode="before")
    @classmethod
    def migrate_v1_uv_packages(cls, data: Any) -> Any:
        """Dukungan kompatibilitas mundur bagi field uv_packages di manifest v1.0."""
        if isinstance(data, dict) and "uv_packages" in data:
            legacy_pkgs = data.pop("uv_packages") or []
            existing = data.get("packages") or []
            data["packages"] = [*existing, *legacy_pkgs]
        return data


class UsageGuide(BaseModel):
    quick_start: str = Field(..., description="Langkah ringkas cara pakai setelah terpasang")
    ai_hint: str = Field(default="", description="Instruksi 1-2 kalimat untuk AI Agent / MCP")


class DesignMdSpec(BaseModel):
    """Deklarasi opsional kontribusi objek UI terhadap ``DESIGN.md`` proyek target."""

    path: str | None = Field(default=None, description="File DESIGN.md/fragmen di dalam objek (relatif, tanpa '..')")
    tokens: dict[str, Any] = Field(default_factory=dict, description="Design tokens (palet, tipografi, spacing)")

    @field_validator("path")
    @classmethod
    def validate_path(cls, v: str | None) -> str | None:
        return None if v is None else _validate_safe_rel_path(v)

    @field_validator("tokens")
    @classmethod
    def reject_secret_tokens(cls, v: dict[str, Any]) -> dict[str, Any]:
        if SECRET_LIKE_RE.search(json.dumps(v, default=str)):
            raise ValueError("design_md.tokens tidak boleh memuat nilai yang tampak seperti rahasia.")
        return v

    @model_validator(mode="after")
    def require_path_or_tokens(self) -> DesignMdSpec:
        if self.path is None and not self.tokens:
            raise ValueError("design_md wajib mengisi path atau tokens.")
        return self


class KitObjectManifest(BaseModel):
    schema_version: Literal["1.0", "1.1"] = "1.1"
    namespace: str = Field(..., pattern=r"^[a-z0-9-]+$")
    slug: str
    version: str
    type: ObjectType
    meta: ObjectMeta
    compatibility: CompatibilitySpec = Field(default_factory=CompatibilitySpec)
    requires: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    parameters: list[ParameterSpec] = Field(default_factory=list)
    install: InstallSpec
    usage: UsageGuide
    design_md: DesignMdSpec | None = None

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, v: str) -> str:
        if not SLUG_RE.match(v):
            raise ValueError(f"Slug harus lowercase-kebab-case: {v}")
        return v

    @field_validator("version")
    @classmethod
    def validate_semver(cls, v: str) -> str:
        if not SEMVER_RE.match(v):
            raise ValueError(f"Versi harus mengikuti SemVer (mis. 1.0.0): {v}")
        return v

    @model_validator(mode="after")
    def validate_install_and_adapter_wiring(self) -> KitObjectManifest:
        if self.type == "template" and not self.install.copier_source:
            raise ValueError("Objek bertipe 'template' wajib mendefinisikan install.copier_source.")
        if self.type == "ui-copy" and not self.install.copy_files:
            raise ValueError("Objek bertipe 'ui-copy' wajib mendefinisikan minimal satu install.copy_files.")
        wiring_cls = ADAPTER_WIRING_SCHEMAS.get(self.compatibility.stack)
        if wiring_cls is not None and self.install.wiring:
            validated = wiring_cls.model_validate(self.install.wiring)
            self.install.wiring = validated.model_dump()
        return self


# =============================================================================
# 2. kit.yaml — Resep Proyek Target (Sinkron 2-Arah Visual Board <-> CLI)
# =============================================================================


class ProjectIdentity(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    slug: str
    stack: str = Field(default="django", pattern=r"^[a-z][a-z0-9-]{1,30}$")
    runtime_version: str = Field(default="6.1", description="Versi framework utama proyek, mis. '6.0', '3.27', '15.0'")
    preset: str | None = None

    @model_validator(mode="before")
    @classmethod
    def migrate_v1_django_version(cls, data: Any) -> Any:
        if isinstance(data, dict) and "django_version" in data and "runtime_version" not in data:
            data["runtime_version"] = data.pop("django_version")
        return data


class TemplateSelection(BaseModel):
    ref: str = Field(..., description="Contoh: @official/django-web@1.0.0")
    answers: dict[str, Any] = Field(default_factory=dict)

    @field_validator("ref")
    @classmethod
    def validate_ref(cls, v: str) -> str:
        if not OBJ_REF_RE.match(v):
            raise ValueError(f"Format ref template tidak valid: {v}")
        return v


class WorkspaceBinding(BaseModel):
    namespace: str
    trust_level: TrustLevel


class RecipeObjectEntry(BaseModel):
    ref: str
    params: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True

    @field_validator("ref")
    @classmethod
    def validate_ref(cls, v: str) -> str:
        if not OBJ_REF_RE.match(v):
            raise ValueError(f"Format ref objek tidak valid: {v}")
        return v


class AiIntegrationConfig(BaseModel):
    sync_agents_md: bool = True
    mcp_enabled: bool = True


class ProjectRecipe(BaseModel):
    schema_version: Literal["1.0", "1.1"] = "1.1"
    project: ProjectIdentity
    template: TemplateSelection
    workspaces: list[WorkspaceBinding] = Field(default_factory=list)
    objects: list[RecipeObjectEntry] = Field(default_factory=list)
    ai: AiIntegrationConfig = Field(default_factory=AiIntegrationConfig)


# =============================================================================
# 3. kit.lock.toml — Lockfile & Jejak Integritas di Proyek Target
# =============================================================================


class LockedFileEntry(BaseModel):
    path: str
    sha256: str = Field(..., pattern=r"^[a-f0-9]{64}$")
    is_ejected: bool = False  # dilepas: milik pengguna sepenuhnya, tidak dilacak/ditimpa/dihapus
    is_pinned: bool = False  # ditahan: tetap dilacak, tetapi upgrade tidak menimpanya

    @field_validator("path")
    @classmethod
    def validate_path(cls, v: str) -> str:
        return _validate_safe_rel_path(v)


class LockedTemplate(BaseModel):
    ref: str
    version: str
    manifest_sha256: str = Field(..., pattern=r"^[a-f0-9]{64}$")


class LockedObjectEntry(BaseModel):
    ref: str
    namespace: str
    slug: str
    version: str
    type: ObjectType
    trust_level: TrustLevel
    manifest_sha256: str = Field(..., pattern=r"^[a-f0-9]{64}$")
    installed_at: datetime
    installed_by: ActorSource
    is_ejected: bool = False
    wiring_snapshot: dict[str, Any] = Field(default_factory=dict, description="Snapshot wiring yang diterapkan adapter")
    env_keys: list[str] = Field(default_factory=list)
    files: list[LockedFileEntry] = Field(default_factory=list)


class LockedDesignMd(BaseModel):
    """Jejak ``DESIGN.md`` terkelola di proyek target (blok radian-kit saja, bukan seluruh berkas)."""

    path: str = "DESIGN.md"
    sha256: str = Field(..., pattern=r"^[a-f0-9]{64}$", description="SHA-256 blok terkelola radian-kit")
    sources: list[str] = Field(default_factory=list, description="Ref objek yang menyumbang token/panduan")
    pulled: list[str] = Field(default_factory=list, description="Ref yang ditarik manual (design pull)")
    synced_at: datetime

    @field_validator("path")
    @classmethod
    def validate_path(cls, v: str) -> str:
        return _validate_safe_rel_path(v)


def migrate_lockfile_v1_0_to_v1_1(data: dict[str, Any]) -> dict[str, Any]:
    """Migrasikan dict ``kit.lock.toml`` v1.0 ke v1.1 secara deterministik (input tidak diubah).

    - ``schema_version`` -> ``"1.1"`` dan ``stack`` default ``"django"`` (v1.0 hanya Django).
    - ``wiring_apps`` / ``wiring_urls`` ("prefix:module") per objek dilebur menjadi
      ``wiring_snapshot`` berbentuk ``DjangoWiringSpec``.
    Input v1.1 dikembalikan sebagai salinan apa adanya (idempoten).
    """
    version = data.get("schema_version", "1.0")
    if version == LOCK_SCHEMA_VERSION:
        return copy.deepcopy(data)
    if version != "1.0":
        raise ValueError(f"schema_version lockfile tidak dikenal: {version!r}")

    migrated = copy.deepcopy(data)
    migrated["schema_version"] = LOCK_SCHEMA_VERSION
    migrated.setdefault("stack", "django")
    for obj in migrated.get("objects", []):
        apps = obj.pop("wiring_apps", [])
        urls = obj.pop("wiring_urls", [])
        includes: list[dict[str, str]] = []
        for raw in urls:
            prefix, sep, module = str(raw).partition(":")
            if not sep:
                raise ValueError(f"wiring_urls v1.0 harus berbentuk 'prefix:module': {raw!r}")
            includes.append({"prefix": prefix, "module": module})
        if "wiring_snapshot" not in obj:
            obj["wiring_snapshot"] = (
                {"django_apps": list(apps), "url_includes": includes, "middleware": []} if apps or includes else {}
            )
    return migrated


class ProjectLockfile(BaseModel):
    schema_version: Literal["1.1"] = "1.1"
    stack: str = Field(default="django", pattern=r"^[a-z][a-z0-9-]{1,30}$")
    generated_by: str = "radian-kit 0.1.0"
    generated_at: datetime
    template: LockedTemplate
    objects: list[LockedObjectEntry] = Field(default_factory=list)
    design_md: LockedDesignMd | None = None

    @model_validator(mode="before")
    @classmethod
    def migrate_v1_0(cls, data: Any) -> Any:
        """Lockfile v1.0 otomatis dimigrasikan ke v1.1 saat divalidasi."""
        if isinstance(data, dict) and data.get("schema_version") == "1.0":  # tanpa versi = v1.1 (default)
            return migrate_lockfile_v1_0_to_v1_1(data)
        return data


# =============================================================================
# 4. Loader & Writer (YAML / TOML)
# =============================================================================


def _read_text(source: str | Path) -> str:
    return source.read_text(encoding="utf-8") if isinstance(source, Path) else source


def _load_yaml_mapping(source: str | Path) -> dict[str, Any]:
    try:
        data = yaml.safe_load(_read_text(source))
    except yaml.YAMLError as exc:
        raise ValueError(f"YAML tidak valid: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("Dokumen YAML harus berupa mapping di level atas.")
    return data


def load_kit_object(source: str | Path) -> KitObjectManifest:
    """Baca & validasi ``kit-object.yaml`` (teks atau ``Path``)."""
    return KitObjectManifest.model_validate(_load_yaml_mapping(source))


def load_recipe(source: str | Path) -> ProjectRecipe:
    """Baca & validasi ``kit.yaml`` (teks atau ``Path``)."""
    return ProjectRecipe.model_validate(_load_yaml_mapping(source))


def load_lockfile(source: str | Path) -> ProjectLockfile:
    """Baca & validasi ``kit.lock.toml``; v1.0 dimigrasikan otomatis ke v1.1."""
    try:
        data = tomllib.loads(_read_text(source))
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"TOML tidak valid: {exc}") from exc
    return ProjectLockfile.model_validate(data)


def dump_lockfile(lockfile: ProjectLockfile) -> str:
    """Serialisasikan lockfile ke TOML v1.1 (urutan field tetap, tanpa nilai None)."""
    data = lockfile.model_dump(mode="python", exclude_none=True)
    for obj in data.get("objects", []):
        for f in obj.get("files", []):
            if not f.get("is_pinned"):
                f.pop("is_pinned", None)  # bawaan False tidak ditulis: lockfile lama tetap identik
    return tomli_w.dumps(data)
