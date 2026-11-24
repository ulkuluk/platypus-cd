# Design Document

## Overview

Design ini menjelaskan cara membangun Fase 0 dan Fase 1 Platypus sesuai `requirements.md` spec `engine-cli`: kerangka repo, model `ServiceSpec` dan `Profile`, Skema_Spec, Core murni, Renderer, tiga Adapter (`gitlab-ci`, `helm`, `argocd`), Chart_Referensi, Validator_Output tanpa jaringan, CLI `platypus validate` dan `platypus render`, Penguji_Golden, serta CI_Proyek.

Urutan otoritas: Bagian 6 `docs/Perencanaan.md` (poin 1-19), lalu `requirements.md`, lalu bagian lain `docs/Perencanaan.md`. Penamaan dan tata letak mengikuti `.kiro/steering/structure.md`. Semua pilihan yang belum ditetapkan dikumpulkan di [Tabel keputusan (menunggu persetujuan)](#tabel-keputusan-menunggu-persetujuan). Bagian design yang bergantung pada baris tabel itu ditandai dengan rujukan `(K-n)` untuk Pertanyaan terbuka nomor n, atau `(K-Tn)` untuk pilihan alat dan implementasi, dan bersifat sementara sampai disetujui.

Prinsip design:

- Core hanya mengolah objek di memori. Membaca berkas, menulis berkas, dan menjalankan program eksternal hanya terjadi di `platypus_cd.cli`.
- Struktur spec dan profile dijaga satu kali di model Pydantic. Skema_Spec dihasilkan dari model itu. Aturan lintas-field ditulis sebagai fungsi Python biasa di Core.
- Output deterministik: urutan Issue, urutan Artefak, isi Artefak, dan Skema_Spec tidak bergantung pada waktu, zona waktu, locale, maupun sistem operasi.
- Pesan Issue tidak pernah menyalin nilai input. Pengecualian terbatas dan disebut eksplisit di bagian Error Handling.

## Architecture

### Komponen dan arah dependensi

```mermaid
flowchart TB
  subgraph cli["platypus_cd.cli (I/O)"]
    CMD["Perintah Typer: validate, render"]
    IO["io: baca YAML, tulis Artefak"]
    OV["output_validator: yamllint, helm, kubeconform"]
    RES["resources: lokasi chart dan schema"]
  end
  subgraph core["platypus_cd.core (tanpa I/O)"]
    ENG["engine: check, evaluate"]
    VS["spec_validation: Validator_Spec"]
    MOD["spec, profile: model Pydantic"]
    SCH["schema: Skema_Spec di memori"]
    RND["render: Renderer Jinja2 + ruamel.yaml"]
    CON["contract: Adapter, Issue, Artifact"]
  end
  subgraph adapters["platypus_cd.adapters"]
    REG["builtin_adapters()"]
    GL["gitlab_ci"]
    HE["helm"]
    AR["argocd"]
  end
  EXT["Program eksternal: yamllint, helm, kubeconform"]
  FILES["Berkas: spec.yaml, profile.yaml, Lokasi_Keluaran"]
  BUNDLE["Repo: charts/generic-service, schemas/kubeconform"]

  CMD --> IO
  CMD --> ENG
  CMD --> OV
  CMD --> REG
  IO --> FILES
  OV --> EXT
  OV --> RES
  RES --> BUNDLE
  ENG --> VS
  VS --> MOD
  VS --> SCH
  ENG --> CON
  REG --> GL
  REG --> HE
  REG --> AR
  GL --> RND
  HE --> RND
  AR --> RND
  GL --> CON
  HE --> CON
  AR --> CON
```

Core tidak mengimpor `platypus_cd.adapters` maupun `platypus_cd.cli`. Daftar Adapter diberikan pemanggil ke `engine.evaluate` (K-T10). Adapter mengimpor Core untuk kontrak, model, dan Renderer. Validator_Output berada di `platypus_cd.cli.output_validator` karena menjalankan program eksternal dan subpaket dibatasi pada `core`, `adapters`, dan `cli` (Requirement 1.12, K-T13).

### Tata letak modul

```
src/platypus_cd/
  __init__.py              __version__
  core/
    __init__.py            API publik Core: check, evaluate, spec_json_schema
    issues.py              Level, Issue, format path, kunci urut Issue
    artifacts.py           Repo, Artifact
    spec.py                ServiceSpec dan sub-model (strict, extra=forbid)
    profile.py             Profile, Environment, SelectedEnvironment
    schema.py              generate Skema_Spec (dict dan bytes), validator jsonschema ter-cache
    messages.py            katalog pesan bahasa Inggris per kode aturan
    spec_validation.py     Validator_Spec: struktural, lintas-field, peringatan
    quantity.py            parse quantity Kubernetes ke Decimal
    resolve.py             Placeholder_Pola, alamat image, default resources, path Artefak
    yamlio.py              pemilihan gaya skalar YAML, konfigurasi ruamel.yaml
    merge.py               deep merge untuk overrides
    render.py              Template, render_yaml, TemplateRenderError
    contract.py            Adapter (Protocol), CONTRACT_VERSION, ApplyContext, Result
    engine.py              check, evaluate
  adapters/
    __init__.py            builtin_adapters()
    gitlab_ci/__init__.py  GitLabCIAdapter
    gitlab_ci/template.py  TEMPLATE (Template ber-versi dan konstanta)
    helm/__init__.py       HelmAdapter
    helm/template.py
    argocd/__init__.py     ArgoCDAdapter
    argocd/template.py
  cli/
    __init__.py            app Typer, main()
    io.py                  baca berkas YAML, tulis Artefak secara atomik
    output_validator.py    Validator_Output
    resources.py           mencari charts/generic-service dan schemas/kubeconform
    write_schema.py        dipakai target make schema untuk menulis schemas/service-v1.json
```

Berkas level atas yang dibuat spec ini: `pyproject.toml`, `README.md`, `LICENSE`, `SECURITY.md`, `.gitattributes`, `Makefile`, `.github/workflows/ci.yml`, `schemas/service-v1.json`, `charts/generic-service/`, dan `golden/`. Lokasi baru yang belum ada di `structure.md` dan butuh persetujuan: `tests/` (K-T6), `schemas/kubeconform/` (K-T7), dan `.gitignore` (K-T15).

### Alur `platypus validate`

```mermaid
sequenceDiagram
  participant U as Pengguna
  participant C as cli
  participant IO as cli.io
  participant E as core.engine
  participant A as Adapter (3)
  U->>C: platypus validate --spec S --profile P --env E
  C->>C: cek argumen yang tidak diberikan
  C->>IO: load_yaml(S), load_yaml(P)
  IO-->>C: mapping atau InputError(path, baris)
  C->>E: check(spec_data, profile_data, E, adapters)
  E->>E: Validator_Spec (profile, environment, spec, lintas-field, peringatan)
  E->>A: validate(spec, profile, env) bila tidak ada Issue error
  A-->>E: list[Issue]
  E-->>C: CheckResult(issues)
  C-->>U: cetak Issue, kode keluar 0 atau 1
```

`check` menjalankan Validator_Spec lalu operasi `validate` tiap Adapter, tanpa `render`. Dengan begitu kekurangan Profile yang bersyarat (misalnya `secrets.kind` saat `secrets` terisi) sudah terlihat di `platypus validate`. Tidak ada berkas yang ditulis (Requirement 15.1).

### Alur `platypus render`

```mermaid
sequenceDiagram
  participant U as Pengguna
  participant C as cli
  participant E as core.engine
  participant A as Adapter (3)
  participant R as core.render
  participant OV as cli.output_validator
  participant FS as Lokasi_Keluaran
  U->>C: platypus render --spec S --profile P --env E --out D
  C->>C: cek argumen, cek D belum ada atau kosong
  C->>E: evaluate(spec_data, profile_data, E, adapters)
  E->>E: check (seperti validate)
  E->>A: render(spec, profile, env) bila tidak ada Issue error
  A->>R: render_yaml(template, context, overrides)
  R-->>A: teks Artefak atau TemplateRenderError
  A-->>E: list[Artifact]
  E-->>C: EngineResult(issues, artifacts)
  alt ada Issue error dari Core
    C-->>U: cetak Issue, keluar 1, tidak menulis apa pun
  else tidak ada Issue error
    C->>OV: check(artifacts)
    OV-->>C: list[Issue]
    alt ada Issue error dari Validator_Output
      C-->>U: cetak Issue, keluar 1, tidak menulis apa pun
    else lolos
      C->>FS: tulis ke folder sementara, lalu rename ke D
      C-->>U: cetak warning dan daftar berkas, keluar 0
    end
  end
```

## Components and Interfaces

### Core: Issue dan Artifact

```python
class Level(StrEnum):
    ERROR = "error"
    WARNING = "warning"

@dataclass(frozen=True, slots=True)
class Issue:
    level: Level
    path: str        # "spec.replicas.max", "profile.environments[0].ingress_class",
                     # "adapter.helm", atau "gitops-repo/helm-values/payment-api/staging.yaml"
    message: str     # bahasa Inggris, tidak kosong, tanpa nilai input

class Repo(StrEnum):
    APP = "app-repo"
    GITOPS = "gitops-repo"

@dataclass(frozen=True, slots=True)
class Artifact:
    repo: Repo
    path: str        # path relatif POSIX, tanpa ".." dan tanpa "/" di awal
    content: str     # UTF-8, akhir baris LF, diakhiri tepat satu "\n"
    adapter: str     # nilai name Adapter pembuat
```

Nilai `Repo` sama dengan nama subfolder di Lokasi_Keluaran dan di `expected/`, sehingga CLI dan Penguji_Golden memakai `f"{artifact.repo}/{artifact.path}"` tanpa pemetaan tambahan (Requirement 8.6, 16.2, 16.4). Satu struktur `Issue` dipakai Validator_Spec, Core, Adapter, dan Validator_Output (Requirement 5.7).

Notasi path dibentuk oleh `format_path(prefix, parts)`. Key ditulis `.key`, indeks ditulis `[i]` dengan basis 0 (Requirement 5.2). Karakter tak tercetak di dalam key di-escape agar keluaran terminal tidak rusak.

Urutan Issue deterministik. Setelah duplikat dihapus, Issue diurutkan dengan kunci `(kelompok, path_natural, level, message)`. Kelompok berurutan: `profile`, pemilihan Environment, `spec`, Adapter, lalu Validator_Output. `path_natural` membandingkan indeks sebagai angka sehingga `[2]` berada sebelum `[10]` (Requirement 5.4, K-27).

### Core: Kontrak_Adapter

```python
CONTRACT_VERSION = "1"

@dataclass(frozen=True)
class SelectedEnvironment:
    index: int             # posisi di Profile.environments, untuk path Issue Profile
    env: Environment

class Adapter(Protocol):
    name: str              # "gitlab-ci", "helm", "argocd"
    contract_version: str  # "1"

    def validate(self, spec: ServiceSpec, profile: Profile,
                 environment: SelectedEnvironment) -> list[Issue]: ...
    def render(self, spec: ServiceSpec, profile: Profile,
               environment: SelectedEnvironment) -> list[Artifact]: ...
    def apply(self, spec: ServiceSpec, profile: Profile,
              environment: SelectedEnvironment, ctx: ApplyContext) -> Result: ...
```

- Parameter ketiga `environment` menambah sketsa 4.2, yang hanya menerima `spec` dan `profile`. Adapter membutuhkan Environment terpilih dan indeksnya untuk path Issue (K-23).
- `contract_version` berupa string bilangan bulat mayor. Core hanya menjalankan Adapter dengan versi yang ada di `SUPPORTED_CONTRACT_VERSIONS = {"1"}`. Versi lain menghasilkan satu Issue `error` dengan path `adapter.<name>` tanpa memanggil Adapter itu (K-25).
- Ketiga Adapter di spec ini mengimplementasikan `apply` sebagai no-op yang mengembalikan `Result(changed=False)`. Core tidak pernah memanggil `apply` (Requirement 8.2, 8.10, K-5).
- Adapter yang didefinisikan di luar `platypus_cd.core` cukup memenuhi Protocol ini dan dimasukkan ke daftar yang diberikan ke `evaluate`. Tidak ada perubahan di `core/` (Requirement 8.5).

### Core: engine

```python
@dataclass(frozen=True)
class CheckResult:
    issues: tuple[Issue, ...]
    spec: ServiceSpec | None
    profile: Profile | None
    environment: SelectedEnvironment | None

@dataclass(frozen=True)
class EngineResult:
    issues: tuple[Issue, ...]
    artifacts: tuple[Artifact, ...]   # kosong bila ada Issue error

def check(spec_data: Mapping[str, object], profile_data: Mapping[str, object],
          environment: str, adapters: Sequence[Adapter]) -> CheckResult: ...
def evaluate(spec_data: Mapping[str, object], profile_data: Mapping[str, object],
             environment: str, adapters: Sequence[Adapter]) -> EngineResult: ...
```

Langkah `evaluate`:

1. Jalankan `check`. Bila ada Issue `error`, kembalikan Issue tanpa Artefak (Requirement 6.5).
2. Untuk setiap Adapter sesuai urutan daftar, panggil `render` di dalam `try`. `TemplateRenderError` menjadi satu Issue sesuai Requirement 9.11. Exception lain menjadi satu Issue sesuai Requirement 8.7. Adapter berikutnya tetap dijalankan agar laporan lengkap (K-26).
3. Bila dua Artefak memiliki `repo` dan `path` yang sama, Core mengembalikan Issue `error` dengan path `adapter.<name>` untuk Adapter kedua.
4. Bila ada Issue `error`, Artefak dibuang seluruhnya. Bila tidak, Artefak diurutkan dengan kunci `(repo, path)` (K-27).

Pemeriksaan kemurnian: `core/` tidak mengimpor `os`, `subprocess`, `socket`, `pathlib`, `shutil`, maupun `io` untuk berkas. Test AST memeriksa impor ini, dan test runtime memasang penjaga pada `builtins.open`, `socket.socket`, dan `subprocess.Popen` selama `check` dan `evaluate` berjalan (Requirement 8.2).

### Core: Validator_Spec

Validator_Spec (`spec_validation.validate_inputs`) bekerja dalam lima tahap. Semua tahap dijalankan tanpa berhenti pada pelanggaran pertama (Requirement 5.3).

| Tahap | Isi | Syarat jalan |
| --- | --- | --- |
| 1. Profile | Model `Profile` (strict, extra=forbid), Placeholder_Pola yang dikenal, nama Environment unik | Selalu |
| 2. Environment | Cari `environment` di `Profile.environments`. Bila tidak ada, satu Issue dengan path `profile.environments` | Tahap 1 tanpa Issue `error` |
| 3. Spec struktural | Skema_Spec dengan jsonschema, lalu model `ServiceSpec` | Selalu |
| 4. Peringatan | `image.tag` bernilai `latest`, termasuk dari default | `image` berupa mapping dan `image.tag` tidak ada atau berupa string |
| 5. Lintas-field | Aturan Requirement 3, hasil pola namespace, akhiran domain | Tahap 3 tanpa Issue `error` pada field yang terlibat; aturan yang butuh Profile juga butuh tahap 1 dan 2 lolos |

Pembagian aturan (K-3):

- Aturan per field (tipe, wajib, field tidak dikenal, pola, panjang, rentang, jumlah entri) dinyatakan di model `ServiceSpec` dan otomatis ikut ke Skema_Spec.
- Aturan lintas-field dan aturan yang butuh Profile ada di `spec_validation.py` sebagai fungsi biasa: `replicas.max >= replicas.min`, `limits >= requests`, `secrets` unik, `secrets` tidak bentrok dengan `env`, `ingress.host` wajib bila `enabled`, akhiran `domain_suffix`, key terlarang di `overrides`, dan hasil `namespace_pattern` yang harus berupa label DNS-1123.

Penggabungan hasil jsonschema dan Pydantic di tahap 3 (Requirement 7.3, 7.8):

1. Validator jsonschema dibangun sekali dari Skema_Spec di memori (`Draft202012Validator`), lalu `iter_errors` mengumpulkan semua pelanggaran.
2. Model `ServiceSpec` dijalankan pada data yang sama. Error Pydantic dipetakan dari `loc` dan `type`.
3. Kedua hasil dinormalkan menjadi pasangan `(path, kode_aturan)` lalu digabung. Setiap path paling banyak mendapat satu Issue struktural. Bila satu field melanggar beberapa aturan, kode dengan prioritas tertinggi dipakai: tipe, lalu wajib atau tidak dikenal, lalu enum, lalu pola, lalu panjang atau rentang (K-14).
4. Pemetaan khusus untuk kata kunci yang melaporkan objek induk: `required` menghasilkan path field yang hilang, `additionalProperties` menghasilkan satu path per key yang tidak dikenal, dan `propertyNames` menghasilkan satu path per key `env` yang melanggar.
5. Pesan diambil dari `messages.py` berdasarkan kode aturan dan parameter dari skema (misalnya batas 1 dan 65535). Teks pesan dari jsonschema dan Pydantic tidak pernah dipakai karena keduanya bisa memuat nilai input.

Pola ditulis dengan `^...$`. Pustaka jsonschema di Python memakai `re.search`, sehingga `$` juga cocok sebelum `\n` terakhir. Model memeriksa pola dengan pencocokan penuh. Akibatnya Skema_Spec bisa menerima string berakhiran `\n` yang ditolak model. Arah selisih ini diizinkan Requirement 7.4 dan 7.5, dan property test menjaga agar tidak ada selisih ke arah sebaliknya.

### Core: Skema_Spec

- `schema.spec_json_schema()` memanggil `ServiceSpec.model_json_schema(by_alias=True)` dengan generator kustom kecil yang menambahkan `$schema` draft 2020-12 dan `$id`, serta tidak menulis `default: null` untuk field dengan default dinamis (`replicas.max`, `resources.*`, `ingress.host`) (K-12, K-28).
- `schema.spec_json_schema_bytes()` menghasilkan `json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"` dalam UTF-8. Hasilnya tidak bergantung pada OS, zona waktu, atau locale (Requirement 7.7).
- Validator_Spec memakai skema di memori, bukan membaca `schemas/service-v1.json`. Test memastikan berkas yang di-commit identik byte demi byte dengan `spec_json_schema_bytes()`, sehingga validasi di memori sama dengan validasi terhadap berkas (Requirement 7.2, 7.3, K-24).
- Bila generator Pydantic tidak menghasilkan kata kunci yang dibutuhkan (misalnya `propertyNames` untuk key `env`), kata kunci itu ditambahkan lewat `json_schema_extra` di model. Property konsistensi model dan skema menjaga keduanya tetap sejalan.

### Core: resolve

Fungsi murni yang dipakai bersama oleh ketiga Adapter dan Validator_Spec:

| Fungsi | Hasil | Requirement |
| --- | --- | --- |
| `substitute(pattern, service, env)` | Ganti setiap `{service}` dan `{env}` | 6.6 |
| `unknown_placeholders(pattern)` | Daftar penanda `{...}` selain dua di atas | 6.14 |
| `image_address(repository, registry_host)` | Tambahkan host bila segmen pertama bukan host (`.`, `:`, atau `localhost`) | 6.9, 6.10 |
| `effective_resources(spec, profile)` | Default per field dari `Profile.defaults.resources` | 6.7, 6.8 |
| `values_path(spec, profile, env)` | `gitops.values_path` setelah substitusi | 10.2, 12.10 |
| `app_path(spec, profile, env)` | `gitops.app_path` setelah substitusi | 11.1 |
| `value_file_ref(values_path, chart_path)` | `posixpath.relpath(values_path, chart_path)` | 11.7 |
| `gitops_repo_url(profile)` | `<host_url>/<gitops.repo>.git` | 11.5, 12.12 |

Karena `values_path` dihitung di satu fungsi, path yang diubah job `update-gitops` selalu sama dengan path Artefak Helm values (Requirement 12.10). Adapter tidak saling bergantung.

### Core: Renderer

Renderer mengubah satu Template ber-versi menjadi teks Artefak.

```python
@dataclass(frozen=True)
class Template:
    adapter: str        # nilai name Adapter, misalnya "helm"
    version: str        # misalnya "1.0.0"
    source: str         # teks Jinja2 yang menghasilkan YAML
    constants: Mapping[str, str]   # misalnya image kaniko, image alpine, paket apk

def render_yaml(template: Template, context: Mapping[str, object],
                overrides: Mapping[str, object] | None = None,
                merge_at: tuple[str, ...] = ()) -> str: ...
```

Pipeline:

```mermaid
flowchart LR
  CTX["context: dict, str, int, bool"] --> J["ImmutableSandboxedEnvironment<br/>StrictUndefined, finalize=yaml_scalar"]
  T["Template.source"] --> J
  J --> TXT["Teks YAML"]
  TXT --> L["ruamel.yaml round-trip load<br/>preserve_quotes"]
  L --> M["deep_merge overrides<br/>di merge_at"]
  M --> D["ruamel.yaml dump<br/>indent 2/4/2, width besar"]
  D --> H["Header versi + isi"]
```

1. Lingkungan Jinja2 adalah `ImmutableSandboxedEnvironment` (subkelas `SandboxedEnvironment`) dengan `undefined=StrictUndefined`, `autoescape=False`, `trim_blocks=True`, `lstrip_blocks=True`, dan `finalize=yaml_scalar` (Requirement 9.1).
2. Template dibuat dengan `from_string(template.source)`. Sumber Template adalah konstanta milik Adapter. Nilai dari spec dan profile hanya masuk lewat `context` dan tidak pernah dijadikan sumber Template, sehingga sintaks Jinja2 di dalam nilai tetap berupa teks (Requirement 9.2, 9.3).
3. Setiap `{{ ... }}` di Template harus menghasilkan satu skalar YAML utuh, yaitu berada setelah `key: ` atau `- ` dan diakhiri akhir baris. Nilai yang perlu digabung, misalnya perintah kaniko, disusun di dalam satu ekspresi dengan operator `~`. Test statis memeriksa aturan ini untuk setiap Template.
4. `yaml_scalar(value)` hanya menerima `str`, `int`, dan `bool`. Tipe lain melempar error yang menjadi `TemplateRenderError`. Untuk `str`, gayanya dipilih oleh `yamlio.scalar_style`:
   - plain bila string tidak kosong, tidak diawali atau diakhiri spasi, tanpa karakter kontrol, dan hasil load ulang `k: <s>` serta `- <s>` dengan aturan YAML 1.2 dan YAML 1.1 sama persis dengan string asal;
   - single-quoted bila tidak bisa plain tetapi tanpa baris baru dan karakter kontrol;
   - double-quoted dengan escape untuk sisanya.
   Pemeriksaan YAML 1.1 mencegah nilai seperti `yes`, `on`, atau `08` dibaca sebagai bool atau angka oleh konsumen yang memakai aturan YAML 1.1 (Requirement 9.9).
5. Teks hasil Jinja2 di-load dengan ruamel.yaml round-trip (`preserve_quotes=True`). Error parse menjadi `TemplateRenderError`.
6. Bila `overrides` tidak kosong, `merge.deep_merge` menggabungkannya di `merge_at` (`()` untuk Helm values, `("spec",)` untuk Argo `Application`). String dari overrides yang tidak aman sebagai plain dibungkus sebagai string ber-kutip dengan oracle yang sama.
7. Dump memakai `indent(mapping=2, sequence=4, offset=2)`, `width` besar agar baris panjang tidak dilipat, `allow_unicode=True`, tanpa `---`. Baris kosong antar job di `.gitlab-ci.yml` dipertahankan oleh mode round-trip.
8. Hasil akhir adalah `header + "\n" + body`, dengan `header = f"# Dihasilkan oleh template {adapter}@{version}. Ubah lewat spec, bukan manual."`. `adapter` dan `version` diambil dari objek `Template`, sehingga mengganti versi di `template.py` Adapter mengubah header tanpa menyentuh Core (Requirement 9.7, 9.8). Akhir baris selalu `\n` dan teks diakhiri tepat satu `\n`.

Semantik `deep_merge(base, override)` (K-2, K-30):

- Bila kedua nilai pada path yang sama berupa map, keduanya digabung per key secara rekursif.
- Selain itu nilai dari override menggantikan nilai dasar, termasuk list dan `null`.
- Key baru ditambahkan di akhir map pada levelnya, dalam urutan override.

### Adapter_Helm

- `name = "helm"`, `contract_version = "1"`, Template `helm@1.0.0`.
- `validate`: memeriksa field Profile yang dibutuhkan. `registry.host`, `gitops.values_path`, `defaults.resources`, dan `ingress_class` sudah wajib di model Profile. `secrets.kind` dan `secret_path_pattern` hanya wajib bila `spec.secrets` tidak kosong, sehingga pemeriksaannya ada di sini dengan path seperti `profile.secrets.kind` dan `profile.environments[0].secret_path_pattern` (Requirement 10.18, K-22).
- `render`: menyusun context lalu memanggil `render_yaml(..., overrides=spec.overrides.helm)`. Path Artefak dari `resolve.values_path`, repo `gitops-repo`.

Bentuk Helm values mengikuti urutan Requirement 10.3. Bentuknya tetap untuk semua kasus, kecuali blok `secrets` (K-1):

| Kunci | Isi |
| --- | --- |
| `nameOverride` | `name` |
| `image` | `repository` dari `image_address`, `tag` setelah default |
| `containerPort` | `port` |
| `replicaCount` | `replicas.min` |
| `autoscaling` | Selalu empat kunci. `enabled` true hanya bila `max > min` |
| `resources` | Empat nilai setelah default per field |
| `env` | List `name`/`value` dalam urutan key di spec. List kosong `[]` bila `env` kosong |
| `secrets` | Hanya ditulis bila `spec.secrets` tidak kosong: `provider`, `path`, `keys` |
| `ingress` | Selalu `enabled`, `className`, `tls`, `path`. `host` ditulis hanya bila diisi |
| `probes` | `path` |

### Adapter_ArgoCD

- `name = "argocd"`, Template `argocd@1.0.0`, Artefak di `resolve.app_path`, repo `gitops-repo`.
- Isi mengikuti contoh 4.9 dengan perubahan Bagian 6 poin 13: header versi dan `metadata.name` `{service}-{env}`.
- `spec.source.helm.valueFiles` berisi satu entri `resolve.value_file_ref(...)`.
- `syncPolicy` adalah konvensi Template v1.0.0, bukan nilai infra. `overrides.argocd` boleh mengubahnya karena hanya `project` dan `destination` yang dilarang (K-31).
- `overrides.argocd` digabung di `("spec",)`, sehingga `apiVersion`, `kind`, dan `metadata` tidak bisa diubah (Requirement 11.11).
- `metadata.labels` hanya berisi `app.kubernetes.io/managed-by: platypus`.

### Adapter_GitLab_CI

- `name = "gitlab-ci"`, Template `gitlab-ci@1.0.0`, satu Artefak `.gitlab-ci.yml` di repo `app-repo`.
- Konstanta Template (`TEMPLATE.constants`): image kaniko, image alpine, dan daftar paket apk `git yq`. Nilai tepatnya dipin saat implementasi dan menjadi bagian dari versi Template (Requirement 12.17).
- `validate`: memeriksa `git.host_url`, `gitops.repo`, `gitops.branch`, `gitops.values_path`. Semuanya sudah wajib di model Profile, jadi pemeriksaan ini hanya aktif bila Adapter dipanggil langsung dengan Profile yang dibangun tanpa validasi. Karena Core menjalankan `validate` Adapter setelah Profile lolos, tidak ada Issue ganda (Requirement 12.15).
- Isi mengikuti contoh 4.9 dengan identitas commit `$GITLAB_USER_EMAIL` dan `$GITLAB_USER_LOGIN` (Requirement 12.16). Job `test` dan entri `test` di `stages` hanya ditulis bila `ci.test.command` tidak kosong.
- Alamat clone disusun `resolve.gitops_repo_url` lalu disisipi `oauth2:${GITOPS_TOKEN}@` setelah skema (Requirement 12.12, 12.13).
- Perintah `git commit -am '...'` tetap seperti contoh. Pipeline yang diulang tanpa perubahan akan gagal di langkah commit (K-32).

### Validator_Output (`platypus_cd.cli.output_validator`)

```python
def check_artifacts(artifacts: Sequence[Artifact], resources: Resources,
                    timeout_s: float = 60.0) -> list[Issue]: ...
```

1. Artefak ditulis ke folder sementara dengan tata letak `app-repo/` dan `gitops-repo/`. Objek Artefak tidak diubah (Requirement 14.11).
2. `yamllint` dijalankan untuk semua Artefak dengan `sys.executable -m yamllint -f parsable --strict -d <config>`. Konfigurasi berupa konstanta Python: `extends: default`, `document-start` dan `line-length` dinonaktifkan (K-T9).
3. Untuk setiap Artefak Helm values: `helm lint --strict <chart> -f <values>` dan `helm template <release> <chart> -f <values> --kube-version <versi>`. Hasil `helm template` diperiksa `kubeconform` (Requirement 14.2, 14.3).
4. Untuk setiap Artefak Argo `Application`: `kubeconform` dengan schema CRD yang dibundel (Requirement 14.9).
5. `kubeconform` dijalankan dengan `-strict`, `-kubernetes-version <versi>`, `-output json`, dan dua `-schema-location` lokal: schema Kubernetes standalone strict dan schema CRD. Lokasi bawaan kubeconform yang mengunduh dari internet tidak dipakai, dan opsi untuk mengabaikan schema yang hilang tidak dipakai. Resource tanpa schema di bundel menjadi Issue `error` (Requirement 14.6, 14.7, K-34).
6. Variabel lingkungan `HELM_CACHE_HOME`, `HELM_CONFIG_HOME`, dan `HELM_DATA_HOME` diarahkan ke folder sementara agar konfigurasi pengguna tidak ikut berpengaruh.
7. Program dicari dengan `shutil.which` pada `PATH`, kecuali `yamllint` yang dijalankan dari interpreter Python yang sama. Program yang tidak ada menghasilkan satu Issue `error` yang menyebut nama program, dan pemeriksaan yang memerlukannya tidak dianggap lolos (Requirement 14.8).
8. Semua pemeriksaan dijalankan sampai selesai. Issue diurutkan per Artefak lalu per alat (`yamllint`, `helm lint`, `kubeconform`).

Bentuk Issue Validator_Output (K-34): `level=error`, `path=<repo>/<path Artefak>`, dan `message` diawali nama alat, lalu path Artefak, nomor baris bila ada, dan ringkasan temuan. Contoh: `yamllint: gitops-repo/argocd/payment-api-staging.yaml:7:3: wrong indentation (indentation)`. Temuan level WARNING dari `yamllint` dan `helm lint` diperlakukan sebagai error lewat `--strict`.

`cli.resources` mencari `charts/generic-service/Chart.yaml` dan `schemas/kubeconform/` dengan naik dari lokasi paket `platypus_cd` sampai root checkout repo. Bila tidak ditemukan, Validator_Output mengembalikan Issue `error` yang menyebut resource yang hilang. Pengemasan chart dan schema ke dalam wheel ditunda ke Fase 5 (K-T16).

### CLI (`platypus_cd.cli`)

```
platypus validate --spec <berkas> --profile <berkas> --env <nama>
platypus render   --spec <berkas> --profile <berkas> --env <nama> --out <folder>
```

- Semua opsi dideklarasikan opsional di Typer lalu diperiksa sendiri, agar satu pesan bisa menyebut setiap input yang tidak diberikan (Requirement 15.8). Typer dibuat dengan `pretty_exceptions_enable=False` agar traceback tidak menampilkan isi variabel lokal (K-T11).
- `cli.io.load_yaml(path)` memakai ruamel.yaml mode `safe` dengan aturan YAML 1.2. Key ganda, tag tidak dikenal, dokumen kosong, dan dokumen yang bukan mapping menjadi `InputError`. Pesan `InputError` hanya memuat path berkas dan, untuk kesalahan YAML, nomor baris dari `problem_mark`. Teks exception ruamel.yaml tidak dicetak karena bisa memuat potongan isi berkas (Requirement 15.7, 16.12).
- Kanal keluaran: Issue dan pesan error ke stderr dengan format `<level> <path>: <message>`. Daftar berkas yang ditulis dan pesan `No issues found.` ke stdout. Tidak ada warna (K-35).
- Kode keluar: `0` bila tidak ada Issue `error`, `1` bila ada Issue `error` dari Core atau Validator_Output, `2` untuk kesalahan input (argumen kurang, berkas tidak ada, YAML tidak valid, Lokasi_Keluaran tidak kosong).
- Penulisan Artefak (K-36): `--out` wajib. Folder itu harus belum ada atau kosong. CLI menulis semua Artefak ke folder sementara di induk yang sama memakai `write_bytes(content.encode("utf-8"))` agar LF tidak diubah di Windows. Setelah semua berhasil, folder sementara di-rename menjadi `--out`. Bila penulisan gagal di tengah jalan, folder sementara dihapus dan `--out` tidak berubah.
- Exception tak terduga ditangkap di `main()`. CLI mencetak `internal error (<NamaKelas>)` tanpa teks exception, lalu keluar dengan kode 1.

### Chart_Referensi (`charts/generic-service`)

| Berkas | Isi |
| --- | --- |
| `Chart.yaml` | `apiVersion: v2`, `name: generic-service`, `version: 0.1.0`, `type: application` |
| `values.yaml` | Bentuk kontrak values dengan nilai netral: `nameOverride: ""`, image `app:latest`, `containerPort: 8080`, `replicaCount: 1`, autoscaling dan ingress nonaktif, `env: []`, `resources: {}`, `probes.path: /healthz`. Tanpa blok `secrets` |
| `templates/_helpers.tpl` | `generic-service.name` = `nameOverride` atau nama chart, dipotong 63 karakter; label `app.kubernetes.io/name` dan `app.kubernetes.io/instance` |
| `templates/deployment.yaml` | `apps/v1`. `replicas` dari `replicaCount` hanya bila autoscaling nonaktif. Port bernama `http`, `env`, `resources`, readiness dan liveness `httpGet` ke `probes.path` |
| `templates/service.yaml` | `v1`, `ClusterIP`, `port` = `containerPort`, `targetPort: http` |
| `templates/ingress.yaml` | `networking.k8s.io/v1`, hanya bila `ingress.enabled`. `pathType: Prefix`. TLS hanya bila `ingress.tls`, `secretName` = `ingress.tlsSecretName` atau `<name>-tls` |
| `templates/hpa.yaml` | `autoscaling/v2`, hanya bila `autoscaling.enabled`. Target CPU `Utilization` |

Blok `secrets` tidak dirujuk template mana pun, sehingga keberadaannya tidak mengubah manifest (Requirement 13.11). Kunci pengganti nama Secret TLS adalah `ingress.tlsSecretName` (Requirement 13.12, K-33).

### Penguji_Golden dan laporan sesi test

- `tests/golden/test_golden.py` membuat satu test pytest per folder langsung di bawah `golden/`. Berkas di root `golden/` diabaikan.
- Setiap kasus: periksa kelengkapan berkas dan aturan "tepat satu dari `expected/` dan `expected-errors.yaml`", baca `case.yaml` dengan model ketat (`environment`, `status`), panggil `core.evaluate` dengan `builtin_adapters()`, lalu bandingkan.
- Kasus positif: himpunan `"<repo>/<path>"` harus sama dengan himpunan berkas di `expected/`, isi dibandingkan sebagai bytes, pasangan `(level, path)` warning dibandingkan dengan `expected-warnings.yaml`, lalu Validator_Output dijalankan dan harus tanpa Issue `error`.
- Kasus negatif: pasangan `(level, path)` Issue `error` dibandingkan dengan `expected-errors.yaml`. Warning tidak dibandingkan (K-38).
- Pesan kegagalan selalu menyebut nama kasus dan path Artefak atau berkas yang bermasalah.
- `tests/conftest.py` mengumpulkan data sesi lalu mencetaknya lewat hook `pytest_terminal_summary`: daftar kasus `draft` (Requirement 19.4), durasi per Kasus_Positif dari awal `evaluate` sampai Validator_Output selesai (Requirement 21), dan laporan gate Fase 0 (Requirement 22.7, 22.10). Laporan ini tidak mengubah hasil test.
- Hasil `helm lint` untuk values bawaan chart di laporan gate diambil dari test chart di sesi pytest yang sama (K-42).

### CI_Proyek (`.github/workflows/ci.yml`)

| Job | Runner | Langkah |
| --- | --- | --- |
| `lint` | `ubuntu-latest` | Setup Python 3.12, `pip install -e .[dev]`, `make lint` |
| `test` | `ubuntu-latest` | Setup Python, `pip install -e .[dev]`, pasang `helm` dan `kubeconform` dari arsip rilis resmi dengan verifikasi checksum, lalu `make test` di dalam network namespace tanpa jaringan |
| `test-windows` | `windows-latest` | Setup Python, `pip install -e .[dev]`, `python -m pytest -m "not external_tools"` untuk memeriksa byte golden di Windows |

- Pemicu: `push` dan `pull_request` (Requirement 1.13).
- Job `lint` dan `test` berjalan paralel. `test` tetap berjalan walau `lint` gagal, dan workflow gagal bila salah satunya gagal (K-10).
- `make test` menjalankan `coverage run -m pytest` lalu `coverage report --fail-under=80` dengan cakupan baris untuk `platypus_cd/core`, `platypus_cd/adapters/gitlab_ci`, `platypus_cd/adapters/helm`, dan `platypus_cd/adapters/argocd` saja (Requirement 22.1, 22.2, K-43).
- Selisih Skema_Spec, `helm lint` chart, golden, CLI offline, dan durasi semuanya berupa test pytest di `make test`, jadi workflow hanya memanggil `make lint` dan `make test` (Requirement 1.9).
- Pemblokiran jaringan: langkah `make test` dijalankan dengan `sudo unshare --net` lalu kembali ke user runner. Di dalam pytest, fixture autouse juga menolak `socket.connect` untuk kode Python. Program eksternal tertahan oleh network namespace (K-T12).
- Tidak ada filter berdasarkan berkas yang berubah (Requirement 22.6).

### Makefile

| Target | Perintah |
| --- | --- |
| `lint` | `python -m ruff check src tests` dan `python -m ruff format --check src tests` |
| `test` | `python -m coverage run -m pytest` lalu `python -m coverage report` |
| `schema` | `python -m platypus_cd.cli.write_schema schemas/service-v1.json`. Modul kecil di `cli` menulis bytes dari `core.spec_json_schema_bytes()`, tanpa redirect shell yang bisa mengubah encoding di Windows |

Setiap resep berupa satu perintah `python -m ...` agar bisa dijalankan sama persis di Windows tanpa `make` (K-11).

## Data Models

### ServiceSpec

Semua model memakai `ConfigDict(strict=True, extra="forbid")`. Tidak ada konversi tipe, dan `null` eksplisit ditolak sebagai tipe salah. "Tidak diisi" berarti key tidak ada (K-15). Alias dipakai untuk `cpuTarget` dan `deployBranch`.

| Field | Tipe Python | Aturan di model dan Skema_Spec |
| --- | --- | --- |
| `version` | `Literal[1]` | `const: 1` |
| `name` | `str` | Label DNS-1123 `^[a-z0-9]([-a-z0-9]*[a-z0-9])?$`, panjang 1-40 |
| `description` | `str = ""` | Maksimal 200 karakter (code point) |
| `image.repository` | `str` | Tata bahasa nama reference Docker tanpa tag dan digest: host opsional (`.`, `:`, atau `localhost`), lalu komponen huruf kecil dipisah `/` (K-16) |
| `image.tag` | `str = "latest"` | Pola tag Docker `^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$` (K-16) |
| `port` | `int` | 1-65535 |
| `replicas.min` | `int = 1` | 1 sampai 2147483647 |
| `replicas.max` | `int`, default dinamis | 1 sampai 2147483647, default = `min` diterapkan setelah validasi |
| `replicas.cpuTarget` | `int = 80` | 10-95 |
| `resources.{requests,limits}.{cpu,memory}` | `str`, default dari Profile | Pola quantity tanpa tanda: angka desimal, lalu satu sufiks `Ki Mi Gi Ti Pi Ei`, `n u m k M G T P E`, atau eksponen `e<n>` (K-16) |
| `env` | `dict[str, str] = {}` | Key `^[A-Z_][A-Z0-9_]*$`, maksimal 50 entri |
| `secrets` | `list[str] = []` | Elemen `^[A-Z_][A-Z0-9_]*$` |
| `ingress.enabled` | `bool = False` | |
| `ingress.host` | `str`, opsional | Subdomain DNS-1123 huruf kecil, maksimal 253, label maksimal 63, label terakhir diawali huruf sehingga IPv4 ditolak, tanpa wildcard dan titik akhir (K-13) |
| `ingress.tls` | `bool = True` | |
| `ingress.path`, `probes.path` | `str = "/"`, `str = "/healthz"` | `^/\S*$` |
| `ci.dockerfile` | `str = "Dockerfile"` | Path relatif `[A-Za-z0-9._/-]`, tanpa segmen `..`, tidak diawali `/` (K-16) |
| `ci.test.command` | `str = ""` | Satu baris, tanpa karakter kontrol, tanpa spasi di awal dan akhir. String kosong berarti tanpa stage test (K-15) |
| `ci.deployBranch` | `str = "main"` | `[A-Za-z0-9._/-]`, tanpa `..`, tidak diawali `-` atau `/` (K-16) |
| `overrides.helm`, `overrides.argocd` | `dict[str, Any] = {}` | Object bebas. Key non-string ditolak |

Round-trip (Requirement 2.17): `to_data(spec) = spec.model_dump(by_alias=True, exclude_none=True)`. Field dengan default dinamis disimpan sebagai `None` sampai diterapkan, sehingga `exclude_none` menghapusnya dan validasi ulang menghasilkan objek yang setara.

### Profile dan Environment

| Field | Wajib | Aturan |
| --- | --- | --- |
| `git.host_url` | Ya | `^https?://` diikuti host dan port opsional, tanpa path dan tanpa `/` di akhir (K-31) |
| `registry.host` | Ya | Host dengan port opsional |
| `gitops.repo` | Ya | Dua segmen atau lebih `[A-Za-z0-9._-]` dipisah `/`, tidak diakhiri `.git` |
| `gitops.branch` | Ya | Sama dengan aturan `ci.deployBranch` |
| `gitops.chart_path` | Ya | Path relatif POSIX, tanpa `..`, tanpa `/` di awal dan akhir |
| `gitops.values_path`, `gitops.app_path` | Ya | Path relatif POSIX berakhiran `.yaml`, Placeholder_Pola hanya `{service}` dan `{env}` |
| `argocd.namespace`, `argocd.project` | Ya | String tidak kosong |
| `secrets.kind` | Bila `spec.secrets` terisi | `openbao` atau `vault` |
| `secrets.addr`, `secrets.mount` | Tidak | String bila diisi. Tidak dipakai di Fase 1 |
| `defaults.resources` | Ya | Empat quantity, aturan sama dengan spec |
| `enforce_domain_suffix` | Ya | `bool` |
| `environments` | Ya | Minimal satu entri, `name` unik |
| `environments[].name` | Ya | Label DNS-1123, panjang 1-22, agar `{service}-{env}` paling panjang 63 (K-21) |
| `environments[].argocd_destination` | Ya | String tidak kosong |
| `environments[].namespace_pattern` | Ya | Placeholder_Pola yang dikenal. Hasil substitusi harus label DNS-1123 |
| `environments[].domain_suffix` | Ya | Hostname, aturan sama dengan `ingress.host` |
| `environments[].ingress_class` | Ya | String tidak kosong |
| `environments[].secret_path_pattern` | Bila `spec.secrets` terisi | Placeholder_Pola yang dikenal |

Semua string wajib harus tidak kosong. String kosong menghasilkan Issue di path field itu (K-22).

### Berkas golden

```yaml
# case.yaml (model ketat: hanya dua field ini)
environment: staging
status: draft
```

```yaml
# expected-errors.yaml dan expected-warnings.yaml: list pasangan level dan path
- level: error
  path: spec.port
```

Isi kasus (K-37):

| Kasus | Perbedaan dari `full` |
| --- | --- |
| `full` | Contoh spec dan profile 4.9 tanpa perubahan |
| `minimal` | Hanya `version`, `name`, `image.repository`, `port` |
| `no-ingress` | `ingress.enabled: false`, tanpa `host`, `tag` eksplisit bukan `latest` |
| `no-autoscaling` | `replicas.max` sama dengan `replicas.min` |
| `no-secrets` | Tanpa `secrets`, sehingga Helm values tanpa blok `secrets` |
| `no-test-stage` | `ci.test.command: ""` |
| `override-helm` | `overrides.helm` berisi map bersarang dan satu list, misalnya `ingress.tlsSecretName` dan `podAnnotations` |
| `warn-latest-tag` | Spec sederhana tanpa secrets dan ingress dengan `image.tag: latest` eksplisit |
| Kasus negatif | Turunan `no-ingress` dengan tepat satu pelanggaran. `unknown-field` memakai `replicas.maximum` |

Kasus positif selain `full`, `minimal`, dan `warn-latest-tag` memakai `tag` eksplisit selain `latest`, sehingga tidak punya `expected-warnings.yaml`. Kasus negatif juga memakai tag eksplisit.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

Generator Hypothesis yang dipakai di bagian ini dijelaskan di Testing Strategy: `valid_inputs` (spec, profile, dan nama Environment yang valid), `tricky_str` (string berisi sintaks Jinja2, nilai khusus YAML 1.1 dan 1.2, `:`, `#`, baris baru, Unicode), katalog mutasi spec dan profile, serta Nilai_Canary.

### Property 1: Input valid tidak menghasilkan error

*For any* spec, profile, dan nama Environment dari `valid_inputs`, `check` mengembalikan nol Issue `error`. Bila `image.tag` diisi selain `latest`, daftar Issue kosong.

**Validates: Requirements 2.1, 4.4, 5.6, 6.1, 6.2**

### Property 2: Satu pelanggaran field spec menghasilkan tepat satu error di path-nya

*For any* input valid dan satu mutasi dari katalog mutasi spec (nilai di luar aturan, tipe lain, field wajib dihapus, field tidak dikenal disisipkan, `secrets` bukan list atau berisi non-string), `check` mengembalikan tepat satu Issue `error`, dan path-nya sama dengan path yang dicatat mutasi itu.

**Validates: Requirements 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9, 2.10, 2.11, 2.12, 2.13, 2.14, 2.15, 2.19, 2.20, 7.8, 20.1**

### Property 3: Satu pelanggaran Profile menghasilkan tepat satu error dan mencegah render

*For any* input valid dan satu mutasi dari katalog mutasi profile (field dihapus, field tidak dikenal, tipe lain, `secrets.kind` tidak sah, Placeholder_Pola tidak dikenal), `evaluate` dengan Adapter pengintai mengembalikan tepat satu Issue `error` dengan path berawalan `profile.` yang sama dengan path mutasi, nol Artefak, dan tidak ada pemanggilan `render`.

**Validates: Requirements 6.4, 6.5, 6.11, 6.12, 6.13, 6.14, 6.15**

### Property 4: Pelanggaran independen dilaporkan bersama

*For any* input valid dan himpunan berisi k mutasi spec atau profile pada path yang berbeda dan tidak saling bergantung, satu kali `check` mengembalikan tepat k Issue `error` dengan k path yang berbeda dan sama dengan path mutasi.

**Validates: Requirements 5.2, 5.3**

### Property 5: Setiap Issue berbentuk sah

*For any* data spec dan profile mentah, termasuk data acak yang bukan spec, setiap Issue dari `check` dan `evaluate` memiliki `level` tepat `error` atau `warning`, pesan tidak kosong, dan path berawalan `spec.`, `profile.`, atau `adapter.`.

**Validates: Requirements 5.1, 5.5**

### Property 6: Model dan Skema_Spec konsisten

*For any* data spec mentah dari generator "hampir valid" (input valid dengan nol atau lebih mutasi), bila model `ServiceSpec` menerima data itu maka validasi jsonschema terhadap Skema_Spec juga menerimanya. Ekuivalennya, data yang ditolak Skema_Spec juga ditolak model.

**Validates: Requirements 7.4, 7.5**

### Property 7: Isi overrides bebas kecuali key terlarang

*For any* objek bersarang acak (map, list, string, angka, bool, `null`) di `overrides.helm` dan `overrides.argocd`, `check` tidak mengembalikan Issue untuk path di bawah `overrides` bila objek itu tidak memuat key level atas `secrets` (Helm) atau `project` dan `destination` (Argo). Bila memuat key terlarang, `check` mengembalikan tepat satu Issue `error` per key terlarang dengan path key tersebut.

**Validates: Requirements 2.16, 3.10, 3.11, 3.12, 7.9**

### Property 8: Replica dan autoscaling

*For any* input valid dengan `replicas.min` dan `replicas.max` acak (termasuk `max` tidak diisi), `check` mengembalikan Issue `error` di `spec.replicas.max` jika dan hanya jika `max < min`. Bila tidak ada error, Helm values memuat `autoscaling.enabled` true jika dan hanya jika `max` efektif lebih besar dari `min`, dengan `max` efektif sama dengan `min` saat tidak diisi.

**Validates: Requirements 3.1, 3.13, 10.9, 10.10**

### Property 9: Perbandingan quantity berdasarkan besaran

*For any* pasangan quantity `requests` dan `limits` untuk `cpu` dan `memory`, masing-masing dari spec atau dari `Profile.defaults.resources`, `check` mengembalikan Issue `error` di `spec.resources.limits.<field>` jika dan hanya jika besaran `limits` lebih kecil dari besaran `requests` menurut oracle `Decimal`. Dua representasi dengan besaran sama (misalnya `500m` dan `0.5`, `1Ki` dan `1024`) tidak pernah menghasilkan error.

**Validates: Requirements 3.2, 3.3, 3.4**

### Property 10: Nama secret ganda dan bentrok dengan env

*For any* input valid yang `secrets`-nya disisipi nama ganda dan nama yang sama dengan key `env` pada indeks acak, `check` mengembalikan tepat satu Issue `error` di `spec.secrets` bila ada nama ganda, dan satu Issue `error` di `spec.secrets[i]` untuk setiap indeks i yang namanya sama dengan key `env`.

**Validates: Requirements 3.5, 3.6**

### Property 11: Host ingress dan akhiran domain

*For any* input valid dengan `ingress.enabled`, `ingress.host` (termasuk tidak diisi), `domain_suffix`, dan `enforce_domain_suffix` acak, `check` mengembalikan Issue `error` di `spec.ingress.host` jika dan hanya jika (`enabled` true dan host tidak diisi) atau (`enforce_domain_suffix` true, host diisi, dan oracle `host == s or host.endswith("." + s)` bernilai false).

**Validates: Requirements 3.7, 3.8, 3.9**

### Property 12: Peringatan tag `latest`

*For any* input valid dengan `image.tag` acak atau tidak diisi, `check` mengembalikan tepat satu Issue `warning` di `spec.image.tag` bila tag tidak diisi atau sama persis dengan `latest`, dan nol Issue `warning` di path itu untuk tag lain.

**Validates: Requirements 4.1, 4.2, 4.3**

### Property 13: Field opsional yang tidak diisi sama dengan nilai default

*For any* input valid dan subset acak field opsional, menghapus field itu dari spec menghasilkan Artefak yang identik byte demi byte dengan spec yang mengisi field itu dengan nilai default-nya, termasuk default per field `resources` dari Profile.

**Validates: Requirements 2.18, 6.7, 6.8**

### Property 14: Round-trip ServiceSpec

*For any* input valid, `ServiceSpec` hasil validasi yang diubah dengan `to_data` lalu divalidasi ulang menghasilkan nol Issue `error` dan objek yang sama dengan objek pertama.

**Validates: Requirements 2.17**

### Property 15: Environment yang tidak ada

*For any* profile valid dengan daftar nama Environment acak dan nama yang diminta di luar daftar itu, `check` mengembalikan tepat satu Issue `error` pemilihan Environment yang pesannya memuat nama yang diminta dan setiap nama di daftar.

**Validates: Requirements 6.3**

### Property 16: Substitusi pola dan alamat image

*For any* pola yang hanya memakai `{service}` dan `{env}`, nama service, dan nama Environment, `resolve.substitute` sama dengan oracle `str.replace` berurutan. *For any* `image.repository` valid dan `registry.host`, `resolve.image_address` sama dengan oracle aturan Bagian 6 poin 14. Path Artefak Helm, path Artefak Argo, `secrets.path`, dan `spec.destination.namespace` sama dengan hasil oracle tersebut.

**Validates: Requirements 6.6, 6.9, 6.10, 10.2, 11.1, 11.9**

### Property 17: Determinisme

*For any* input valid atau tidak valid, dua kali pemanggilan `check` dan `evaluate` menghasilkan daftar Issue yang sama (urutan, level, path, pesan) dan Artefak yang identik byte demi byte. Dua kali generate Skema_Spec menghasilkan bytes yang sama.

**Validates: Requirements 5.4, 7.7, 9.5**

### Property 18: Sintaks template di nilai tetap literal

*For any* input valid yang salah satu nilai string-nya (di spec, profile, atau overrides) diganti string berisi `{{ ... }}`, `{% ... %}`, atau `{# ... #}`, setiap Artefak yang memuat nilai itu, setelah di-parse, memuat string yang sama persis dan tidak memuat hasil evaluasinya.

**Validates: Requirements 9.2, 9.3**

### Property 19: Header versi Template

*For any* input valid, baris pertama setiap Artefak sama dengan `# Dihasilkan oleh template <name>@<version>. Ubah lewat spec, bukan manual.`, dengan `name` dan `version` diambil dari Adapter dan Template pembuatnya.

**Validates: Requirements 9.7, 11.12, 12.2**

### Property 20: Proyeksi Helm values

*For any* input valid tanpa `overrides.helm`, Adapter_Helm menghasilkan tepat satu Artefak `gitops-repo`. Hasil parse-nya memiliki kunci level atas dalam urutan kontrak, dan setiap kunci sama dengan proyeksi oracle dari spec, profile, dan Environment: `nameOverride`, `image`, `containerPort`, `replicaCount`, `resources`, `ingress`, `probes`, serta blok `secrets` yang hanya berisi `provider`, `path`, dan `keys` dengan `keys` sama dengan `secrets` di spec.

**Validates: Requirements 9.4, 9.10, 10.1, 10.3, 10.4, 10.5, 10.6, 10.7, 10.8, 10.11, 10.12, 10.13, 10.14, 10.15, 10.17, 20.5**

### Property 21: Nilai env tetap string

*For any* map `env` dengan nilai dari `tricky_str`, hasil parse Helm values dengan aturan YAML 1.2 dan YAML 1.1 sama-sama memberi list `env` dengan satu entri per key dalam urutan spec, dan setiap `value` bertipe string yang sama persis dengan nilai di spec.

**Validates: Requirements 9.9, 10.11**

### Property 22: Deep merge overrides

*For any* Helm values dasar hasil render dan objek `overrides.helm` acak tanpa key terlarang, hasil parse Artefak sama dengan oracle `reference_merge(base, override)`. *For any* objek `overrides.argocd` acak tanpa key terlarang, hasil parse Argo `Application` sama dengan oracle yang menggabungkan override ke `spec`, dan `apiVersion`, `kind`, serta `metadata` tidak berubah.

**Validates: Requirements 10.16, 11.11**

### Property 23: Proyeksi Argo Application

*For any* input valid tanpa `overrides.argocd`, Adapter_ArgoCD menghasilkan tepat satu Artefak `gitops-repo` yang hasil parse-nya sama dengan proyeksi oracle: `apiVersion`, `kind`, `metadata.name` = `<service>-<env>`, `metadata.namespace`, label managed-by, `spec.project`, `spec.source` (`repoURL`, `targetRevision`, `path`), `spec.destination.server`, dan `spec.syncPolicy`.

**Validates: Requirements 8.6, 11.2, 11.3, 11.4, 11.5, 11.6, 11.8, 11.10**

### Property 24: Referensi valueFiles kembali ke path Helm values

*For any* `chart_path` dan `values_path` relatif yang valid, entri tunggal `spec.source.helm.valueFiles` memenuhi `posixpath.normpath(posixpath.join(chart_path, entry)) == values_path_tersubstitusi`.

**Validates: Requirements 11.7**

### Property 25: Proyeksi `.gitlab-ci.yml`

*For any* input valid, Adapter_GitLab_CI menghasilkan tepat satu Artefak `app-repo` dengan path `.gitlab-ci.yml`. Hasil parse-nya memiliki kunci level atas `stages`, `variables`, `test` (hanya bila `ci.test.command` tidak kosong), `build`, `update-gitops` dalam urutan itu. `stages`, `variables.IMAGE`, perintah kaniko, `rules`, `script` job `test` (sama persis dengan `ci.test.command` untuk nilai dari `tricky_str` yang sah), pesan commit, branch push, dan identitas commit sama dengan proyeksi oracle. `GITOPS_TOKEN` hanya muncul sebagai `${GITOPS_TOKEN}`.

**Validates: Requirements 12.1, 12.3, 12.4, 12.5, 12.6, 12.7, 12.8, 12.9, 12.11, 12.13, 12.16**

### Property 26: Konsistensi antar Artefak

*For any* input valid, job `update-gitops` memuat tepat satu perintah `yq` dan path berkasnya sama dengan path Artefak Helm values. Alamat clone setelah `oauth2:${GITOPS_TOKEN}@` dihapus sama dengan `spec.source.repoURL` di Argo `Application`.

**Validates: Requirements 12.10, 12.12, 12.18**

### Property 27: Tanpa nilai infra yang di-hardcode

*For any* input valid dari generator yang semua nilai infra, nama service, dan nama Environment-nya berbeda dari contoh 4.9, Artefak `.gitlab-ci.yml` tidak memuat `registry.example.com`, `git.example.com`, `group/infra`, `payment-api`, maupun `staging`, dan memuat nilai host registry, host Git, `gitops.repo`, `gitops.branch`, `ci.deployBranch`, `ci.dockerfile`, nama service, dan nama Environment dari input.

**Validates: Requirements 12.14**

### Property 28: Core tanpa I/O

*For any* input (valid maupun tidak), menjalankan `check` dan `evaluate` dengan penjaga yang membuat `builtins.open`, `socket.socket`, dan `subprocess.Popen` melempar error tidak pernah memicu penjaga tersebut, dan tidak ada operasi `apply` Adapter yang dipanggil.

**Validates: Requirements 8.2**

### Property 29: Exception Adapter terisolasi

*For any* jenis exception, operasi (`validate` atau `render`), dan posisi Adapter palsu di daftar, `evaluate` tidak meneruskan exception, mengembalikan tepat satu Issue `error` dengan path `adapter.<name>` yang pesannya menyebut name Adapter dan nama operasi, tidak memuat teks exception, dan tidak mengembalikan Artefak.

**Validates: Requirements 8.7**

### Property 30: Nilai_Canary tidak bocor

*For any* Nilai_Canary yang disisipkan ke `secrets` berbentuk map, ke elemen `secrets` yang bukan string, atau ke `overrides.helm.secrets`, tidak ada pesan maupun path Issue dari `check`, keluaran stdout dan stderr `platypus validate`, keluaran `platypus render`, maupun isi Artefak yang memuat Nilai_Canary itu.

**Validates: Requirements 20.2, 20.3, 20.4, 20.6**

### Property 31: CLI saat ada error

*For any* input yang menghasilkan setidaknya satu Issue `error` di Core, `platypus validate` dan `platypus render` keluar dengan kode 1 dan mencetak setiap Issue sebagai `<level> <path>: <message>` dalam urutan yang dikembalikan Core. `platypus render` tidak membuat Lokasi_Keluaran dan tidak memanggil Validator_Output.

**Validates: Requirements 15.3, 15.6, 16.7, 16.8**

### Property 32: Pesan error YAML hanya path dan nomor baris

*For any* berkas spec atau profile yang dibuat tidak valid sebagai YAML pada baris acak dan memuat Nilai_Canary di baris itu, keluaran `platypus validate` dan `platypus render` memuat path berkas dan nomor baris yang benar, tidak memuat Nilai_Canary maupun isi baris, dan kode keluar 2.

**Validates: Requirements 15.7, 16.12**

### Property 33: Tata letak dan isi berkas keluaran

*For any* daftar Artefak acak dengan path unik dan isi Unicode berakhir LF, penulis Artefak CLI membuat tepat berkas `<out>/<repo>/<path>` untuk setiap Artefak, tidak ada berkas lain, dan isi setiap berkas sama byte demi byte dengan `content.encode("utf-8")`.

**Validates: Requirements 16.2, 16.3, 16.4, 16.5**

## Error Handling

### Kategori error

| Sumber | Bentuk | Kode keluar CLI | Artefak ditulis |
| --- | --- | --- | --- |
| Argumen tidak diberikan | Satu pesan menyebut setiap opsi yang kurang | 2 | Tidak |
| Berkas tidak ada atau tidak bisa dibaca | Pesan dengan path berkas | 2 | Tidak |
| YAML tidak valid, kosong, atau bukan mapping | Pesan dengan path berkas dan nomor baris, tanpa isi baris | 2 | Tidak |
| Lokasi_Keluaran sudah berisi berkas | Pesan dengan path folder | 2 | Tidak |
| Validator_Spec (spec, profile, Environment) | Issue `spec.*` atau `profile.*` | 1 bila ada error | Tidak |
| `validate` Adapter, versi kontrak tidak didukung, path Artefak ganda | Issue `adapter.<name>` | 1 | Tidak |
| `TemplateRenderError` | Satu Issue `adapter.<name>` berisi `<name>@<versi>` | 1 | Tidak |
| Exception lain dari Adapter | Satu Issue `adapter.<name>` berisi name, operasi, dan nama kelas exception | 1 | Tidak |
| Program eksternal tidak ada, timeout, atau keluar non-nol tanpa keluaran yang bisa dipetakan | Issue berisi nama alat, path Artefak, dan kode keluar atau "timeout" | 1 | Tidak |
| Chart_Referensi atau schema bundel tidak ditemukan | Issue berisi resource yang hilang | 1 | Tidak |
| Gagal menulis berkas | Pesan dengan path, folder sementara dihapus | 1 | Tidak |
| Exception tak terduga di CLI | `internal error (<NamaKelas>)` | 1 | Tidak |

### Aturan pesan

- Pesan Issue disusun dari katalog `core/messages.py` berdasarkan kode aturan dan parameter dari skema atau model (batas angka, pola, nama field). Nilai input tidak pernah disalin ke pesan. Ini menutup Requirement 20.4 secara umum, tidak hanya untuk path `secrets` (K-18).
- Pengecualian yang boleh muncul di pesan: nama Environment yang diminta dan daftar nama Environment (Requirement 6.3), name Adapter, nama operasi, nama kelas exception, `<adapter>@<versi>`, path berkas yang diberikan pengguna, dan baris keluaran alat eksternal tentang Artefak. Artefak tidak memuat nilai secret (Requirement 20.5), sehingga keluaran alat tentang Artefak juga tidak memuatnya.
- `str()` dari `pydantic.ValidationError`, error jsonschema, error ruamel.yaml, dan exception Adapter tidak pernah dicetak, karena teks itu bisa memuat nilai input.
- Typer dibuat tanpa pretty exceptions sehingga traceback tidak menampilkan variabel lokal (K-T11).
- Fase 1 tidak menulis log. Semua keluaran berupa pesan CLI di atas.

## Testing Strategy

### Pendekatan

Framework test adalah pytest, sesuai `tech.md`. Property-based testing cocok untuk spec ini karena Core dan Adapter adalah fungsi murni dengan ruang input besar: string bebas, map bersarang, quantity, path, dan pola. Bagian yang menyentuh program eksternal, chart, CI, dan isi repo diuji dengan test contoh, integrasi, dan smoke.

| Jenis | Cakupan | Alat |
| --- | --- | --- |
| Property | Property 1-33 | Hypothesis (K-T5) |
| Unit | Katalog pesan, `format_path`, parser quantity, `scalar_style`, pemetaan error jsonschema dan Pydantic, parser keluaran `yamllint`, `helm lint`, `kubeconform` dari contoh keluaran yang direkam, aturan `{{ }}` di Template, sidik jari Template (K-6) | pytest |
| Golden | 8 Kasus_Positif dan 7 Kasus_Negatif, termasuk Validator_Output | pytest, program eksternal |
| Integrasi chart | `helm lint --strict` dan `helm template` untuk values bawaan dan values setiap Kasus_Positif; pemeriksaan Deployment, Service, Ingress, HPA, probe; blok `secrets` tidak mengubah manifest; `ingress.tlsSecretName` | pytest, `helm` |
| Integrasi CLI offline | `platypus validate` dan `platypus render` sebagai subprocess untuk setiap Kasus_Positif, hasil dibandingkan dengan `expected/` | pytest, network namespace (K-T12) |
| Determinisme lintas lingkungan | Subprocess dengan `TZ` dan `LANG` berbeda; job Windows membandingkan byte golden | pytest |
| Smoke repo | `pyproject.toml`, `LICENSE` (hash teks Apache-2.0), `README.md`, `SECURITY.md`, `.gitattributes`, workflow, folder `src/platypus_cd`, tidak ada impor `platypus`, isi `golden/`, schema bundel, Skema_Spec sama dengan hasil generate | pytest |
| Hook laporan | Daftar `draft`, durasi, laporan gate Fase 0 diuji dengan fixture `pytester` | pytest |

### Konfigurasi property test

- Setiap property diimplementasikan oleh satu test Hypothesis.
- Profil Hypothesis `ci` di `tests/conftest.py`: `max_examples` minimal 100, `derandomize=True` agar hasil CI bisa diulang, `deadline=None`.
- Setiap test diberi komentar dengan format: `# Feature: engine-cli, Property <n>: <judul property>`.
- Test property yang memanggil CLI (Property 30-32) memakai `typer.testing.CliRunner` di dalam proses dan Validator_Output palsu, sehingga tetap murah dijalankan 100 kali.

### Generator utama

- `valid_inputs()`: spec, profile, dan nama Environment yang memenuhi semua aturan. Generator menyusun nilai dari strategi per field (nama DNS-1123, quantity dengan berbagai sufiks, map `env` sampai 50 entri, `secrets` unik dan tidak bentrok, host yang berakhir dengan `domain_suffix` bila penegakan aktif).
- `spec_mutations()` dan `profile_mutations()`: daftar fungsi `(data) -> (data_baru, path_yang_diharapkan)`. Setiap mutasi melanggar tepat satu aturan. Katalog ini dipakai Property 2, 3, 4, dan 6.
- `tricky_str()`: string dengan sintaks Jinja2, `true`, `yes`, `on`, `null`, `~`, `08`, `0x1F`, `1e3`, `2024-01-01`, `: `, ` #`, `- `, kutip, baris baru, tab, dan Unicode.
- `canary()`: string acak unik dengan awalan tetap, misalnya `CANARY-<hex>`.

### Struktur folder tes (K-T6)

```
tests/
  conftest.py            profil Hypothesis, penjaga socket, hook laporan sesi
  strategies.py          generator bersama
  unit/core/
  unit/adapters/
  unit/cli/
  property/              satu berkas per kelompok property
  golden/test_golden.py
  chart/test_chart.py
  cli/test_cli_offline.py
  repo/test_repo_layout.py
```

Test yang butuh `helm` atau `kubeconform` diberi marker `external_tools`. Job `test` Linux menjalankan semua test. Job `test-windows` menjalankan `-m "not external_tools"`. Bila program eksternal tidak ada di mesin kontributor, test tersebut gagal dengan pesan yang menyebut programnya, bukan di-skip (K-38).

### Cakupan

`coverage run -m pytest` lalu `coverage report` dengan `fail_under = 80`, cakupan baris, dan `include` hanya `src/platypus_cd/core/*`, `src/platypus_cd/adapters/gitlab_ci/*`, `src/platypus_cd/adapters/helm/*`, dan `src/platypus_cd/adapters/argocd/*` (Requirement 22.1, 22.2, K-T4).

## Tabel keputusan (menunggu persetujuan)

Nomor 1-43 sama dengan nomor di "Pertanyaan terbuka" `requirements.md`. Nomor T1-T16 adalah pilihan alat dan implementasi yang belum ditetapkan. Setiap usulan memilih opsi yang paling sederhana dan paling aman.

| No | Topik | Usulan | Alasan | Alternatif | Rujukan |
| --- | --- | --- | --- | --- | --- |
| 1 | Isi golden selain `full` | Helm values berbentuk tetap. `autoscaling` selalu empat kunci. `ingress` selalu memuat `enabled`, `className`, `tls`, `path`, dan `host` hanya bila diisi. Blok `secrets` dihilangkan bila `secrets` kosong | Template hampir tanpa cabang; chart selalu menemukan kuncinya; path secret yang tidak dipakai tidak ditulis | Hilangkan blok `ingress` dan `autoscaling` saat nonaktif; tulis `secrets` dengan `keys: []` | PT 1; Req 10.3, 10.12, 17.13 |
| 2 | Semantik deep merge | Map digabung rekursif. Nilai lain, termasuk list dan `null`, menggantikan nilai dasar. `project` dan `destination` di `overrides.argocd` ditolak walau nilainya sama | Sama dengan cara Helm menggabungkan values; mudah diprediksi | List disambung; `null` menghapus key | PT 2; Req 3.11, 3.12, 10.16, 11.11 |
| 3 | Peran jsonschema | Model `ServiceSpec` dan Skema_Spec memuat aturan per field saja. Aturan lintas-field berupa fungsi Python di Core | Skema tetap hasil generate murni sehingga konsistensi dua arah terjaga | Nyatakan sebagian aturan lintas-field di skema dengan `if`/`then` | PT 3; Req 7.4, 7.5 |
| 4 | Pemilihan adapter per profile | Tidak masuk Fase 1. Ketiga Adapter selalu dijalankan. `enabled_adapters` dipertimbangkan di Fase 2 | Profile tetap sama dengan contoh 4.9 | Field opsional `enabled_adapters` sekarang | PT 4 |
| 5 | `apply` pada adapter tanpa efek samping | No-op yang mengembalikan `Result(changed=False)`. Core tidak memanggilnya | Kontrak seragam untuk semua Adapter | Lempar `NotImplementedError` | PT 5; Req 8.10 |
| 6 | Kenaikan versi Template | Setiap perubahan teks Template atau konstantanya menaikkan versi semver: patch untuk format, minor untuk kunci baru, mayor untuk perubahan kontrak values. Test sidik jari (sha256 sumber dan konstanta per versi) gagal bila isi berubah tanpa versi baru | Header selalu mencerminkan isi Template | Naikkan versi hanya bila output berubah | PT 6; Req 9.8 |
| 7 | Versi Kubernetes untuk `kubeconform` | Satu versi minor, yaitu rilis minor tertua yang masih didukung upstream (kubernetes.io/releases) saat implementasi. Versi tepat dipin saat implementasi di satu konstanta, dipakai untuk nama folder schema, `-kubernetes-version`, dan `helm template --kube-version` | Cocok untuk cluster yang tidak selalu terbaru (k3s, homelab) dan masih didukung; `apps/v1`, `networking.k8s.io/v1`, `autoscaling/v2` sudah tersedia lama | Versi minor terbaru; beberapa versi sekaligus | PT 7; Req 14.7 |
| 8 | Isi `README.md` | Nama produk, distribusi, perintah CLI, ringkasan satu paragraf, status Fase 1, instalasi dari checkout (`pip install -e .[dev]`), contoh `validate` dan `render`, program eksternal yang dibutuhkan beserta versinya, lisensi | Cukup untuk kontributor; quickstart menyusul di Fase 5 | Dokumentasi lengkap sekarang | PT 8; Req 1.4 |
| 9 | Cakupan target `lint` | `ruff check` dan `ruff format --check` pada `src/` dan `tests/`. YAML golden diperiksa `yamllint` lewat test, chart lewat `helm lint`. Tanpa pemeriksa tipe | Satu alat lint | Tambah `yamllint` untuk YAML repo; tambah mypy | PT 9; Req 1.7 |
| 10 | Susunan workflow | Satu workflow `ci.yml` dengan job `lint`, `test`, dan `test-windows` yang berjalan paralel. `test` tetap berjalan bila `lint` gagal. Semua gate berupa test di `make test` | Satu tempat; kegagalan lint tidak menyembunyikan hasil test | Job berurutan; workflow terpisah per gate | PT 10 |
| 11 | `Makefile` di Windows | Setiap resep satu perintah `python -m ...`. Kontributor Windows menjalankan perintah yang sama langsung atau memasang GNU make. README mencantumkan perintahnya | Tanpa skrip tambahan | Skrip PowerShell; nox atau tox | PT 11 |
| 12 | Draft JSON Schema | Draft 2020-12, bawaan generator Pydantic v2, divalidasi dengan `Draft202012Validator` | Tanpa konversi | Draft 7 | PT 12; Req 7.1 |
| 13 | Hostname valid | Subdomain DNS-1123 huruf kecil, panjang paling banyak 253, label paling banyak 63, label terakhir diawali huruf sehingga IPv4 ditolak. Tanpa wildcard, titik akhir, huruf besar, dan IPv6. Panjang dihitung dalam code point (semua karakter yang sah adalah ASCII) | Sejalan dengan host Ingress Kubernetes non-wildcard | Izinkan wildcard `*.` | PT 13; Req 2.13 |
| 14 | Satuan "satu pelanggaran" | Per path paling banyak satu Issue struktural dengan prioritas tipe, lalu wajib atau tidak dikenal, lalu enum, pola, dan panjang atau rentang. Aturan lintas-field dilewati bila field terkait sudah gagal. Nama ganda di `secrets` menghasilkan satu Issue di `spec.secrets` berapa pun jumlah pengulangannya | Laporan ringkas dan deterministik | Satu Issue per aturan yang dilanggar | PT 14; Req 5.3 |
| 15 | `null` dan arti kosong | `null` eksplisit ditolak sebagai tipe salah. "Tidak diisi" berarti key tidak ada. `description: ""` sah. `ci.test.command` kosong berarti `""`; string hanya spasi ditolak. `secrets: []` sah | Tanpa konversi diam-diam (Bagian 6 poin 15) | `null` dianggap tidak diisi | PT 15 |
| 16 | Batas dan pola tambahan | `replicas` paling besar 2147483647 (int32). Quantity tanpa tanda, nol sah. `image.repository` mengikuti tata bahasa nama Docker, digest `@` ditolak. `image.tag` mengikuti pola tag Docker. `ci.dockerfile` dan `ci.deployBranch` hanya `[A-Za-z0-9._/-]` tanpa segmen `..`. `ci.test.command` satu baris tanpa karakter kontrol. Escaping YAML ditangani `yaml_scalar` | Mencegah nilai yang memecah perintah shell atau ekspresi `rules`; batas replica adalah kebijakan infra sehingga tidak di-hardcode (invarian 5) | Batas replica di profile; izinkan digest | PT 16 |
| 17 | Path Issue untuk nilai dari Profile | Tetap `spec.resources.limits.<field>`. Pesan menyebut bahwa nilainya berasal dari `profile.defaults.resources` | Sesuai Req 3.2 dan 3.3; satu titik perbaikan bagi pengguna | Path menunjuk field Profile | PT 17 |
| 18 | Nama key secret di pesan Issue | Tidak boleh. Pesan tidak memuat nilai input apa pun, termasuk nama key. Path indeks sudah menunjuk elemennya | Paling aman (Req 20.4) | Sebut nama key | PT 18 |
| 19 | `domain_suffix` dan `overrides.argocd` bersarang | Penegakan berlaku selama `ingress.host` diisi, walau `enabled` false. Hanya key level atas `project` dan `destination` di `overrides.argocd` yang ditolak | Sesuai teks Req 3.8; key bersarang tidak mengubah `spec.project` atau `spec.destination` | Hanya saat `enabled`; tolak juga key bersarang | PT 19 |
| 20 | Peringatan `latest` | Hanya `latest` persis, karena tag Docker peka huruf besar. Warning tetap dilaporkan walau ada error, selama `image` berupa mapping dan `tag` berupa string atau tidak diisi | `Latest` adalah tag lain | Tidak peka huruf besar | PT 20 |
| 21 | Aturan `Environment.name` | Label DNS-1123 panjang 1-22, unik, dibandingkan persis. `environments` minimal satu entri. Hasil `namespace_pattern` harus label DNS-1123 paling panjang 63 | `{service}-{env}` paling panjang 40 + 1 + 22 = 63 | Batas panjang lain | PT 21 |
| 22 | Field Profile wajib dan bersyarat | Semua field contoh 4.9 wajib, kecuali `secrets.kind` dan `secret_path_pattern` (wajib bila `spec.secrets` terisi, diperiksa Adapter_Helm) serta `secrets.addr` dan `secrets.mount` (opsional, tidak dipakai di Fase 1). String wajib tidak boleh kosong | Profile untuk service tanpa secret tetap bisa dipakai | Semua field wajib | PT 22; Req 6.4, 10.18 |
| 23 | Parameter Environment di kontrak | Parameter ketiga `environment: SelectedEnvironment` (Environment dan indeksnya) pada `validate`, `render`, dan `apply` | Eksplisit; indeks dibutuhkan untuk path Issue Profile | Objek Profile "resolved" yang memuat Environment terpilih | PT 23 |
| 24 | Skema_Spec dan Template sebagai data | Skema_Spec dihasilkan di memori dari model. Template berupa konstanta Python di `adapters/<nama>/template.py` | Tidak ada pembacaan berkas saat Core berjalan | Berkas `.j2` dibaca saat import lewat `importlib.resources` | PT 24 |
| 25 | Format `contract_version` | String bilangan mayor, `"1"`. Versi yang tidak didukung menghasilkan Issue `adapter.<name>` dan Adapter tidak dijalankan | Sederhana | Semver lengkap dengan aturan kompatibilitas | PT 25 |
| 26 | Kegagalan Adapter | Adapter lain tetap dijalankan. Semua Artefak dibuang bila ada error. Pesan berisi name, operasi, dan nama kelas exception, tanpa teks exception. `TemplateRenderError` (Req 9.11) dan exception lain (Req 8.7) ditangani terpisah sehingga satu kegagalan menghasilkan satu Issue | Laporan lengkap tanpa risiko bocor | Berhenti pada Adapter pertama yang gagal | PT 26 |
| 27 | Urutan Artefak dan Issue | Artefak diurutkan `(repo, path)`. Issue diurutkan `(kelompok, path natural, level, message)` | Deterministik dan tidak bergantung urutan registrasi | Urutan registrasi Adapter | PT 27; Req 5.4 |
| 28 | Default `resources` di Skema_Spec | Dikonfirmasi: Skema_Spec tidak memuat default `resources` | Invarian 5 | Tidak ada | PT 28 |
| 29 | Urutan entri dan encoding | `env` mengikuti urutan key di berkas spec. `secrets.keys` mengikuti urutan spec. UTF-8 tanpa BOM, LF, tepat satu newline di akhir. OS yang diuji: Ubuntu (lengkap) dan Windows (render dan golden) | Mengikuti urutan yang ditulis pengguna | Urut alfabet | PT 29; Req 9.6 |
| 30 | Kunci tambahan dari `overrides.helm` | Ditambahkan di akhir map pada levelnya, dalam urutan override | Urutan kunci kontrak tetap di depan | Urut alfabet | PT 30 |
| 31 | Detail Argo `Application` | `syncPolicy` adalah konvensi Template dan boleh diubah `overrides.argocd`. `git.host_url` tanpa `/` di akhir dan tanpa path. `gitops.repo` tidak boleh berakhiran `.git`. `chart_path` dan `values_path` relatif tanpa `..`. Label hanya managed-by | Kasus `//` dan `.git.git` dicegah lewat validasi, bukan normalisasi diam-diam | Normalisasi otomatis; GitLab di subpath | PT 31 |
| 32 | Detail job CI | Konteks build selalu `$CI_PROJECT_DIR`; Dockerfile di subfolder diatur lewat `ci.dockerfile`. Perintah `git commit -am` tetap seperti contoh 4.9, sehingga pipeline ulang tanpa perubahan gagal di langkah commit tanpa mengubah repo. `image.tag` di spec hanya menjadi tag awal di Helm values | Mengikuti contoh 4.9 | Commit bersyarat dengan `git diff --quiet` | PT 32 |
| 33 | Detail resource chart | `replicas` tidak ditulis saat HPA aktif. Port Service sama dengan `containerPort`. Nama resource dari `nameOverride` atau nama chart. Values bawaan bernilai netral. `helm lint --strict`. `pathType: Prefix`. HPA `autoscaling/v2`. Tepat satu resource per jenis. Kunci nama Secret TLS: `ingress.tlsSecretName` | Praktik umum; HPA tidak bertabrakan dengan `selfHeal` Argo | Port Service 80; `ImplementationSpecific` | PT 33; Req 13.3-13.12 |
| 34 | Issue Validator_Output | `path` = `<repo>/<path Artefak>`, nomor baris di pesan. Warning alat diperlakukan sebagai error (`--strict`). Semua pemeriksaan dijalankan sampai selesai, diurutkan per Artefak lalu per alat. Resource tanpa schema di bundel menjadi error. Program dicari di `PATH`, `yamllint` dari interpreter yang sama. Timeout 60 detik per proses | Gagal ke arah aman | Field Issue terpisah untuk nomor baris; warning alat menjadi Issue `warning` | PT 34 |
| 35 | Format keluaran CLI | Issue ke stderr dengan format `<level> <path>: <message>`. Daftar berkas dan `No issues found.` ke stdout. Kode keluar 0, 1, dan 2. Bila kedua berkas bermasalah, keduanya dilaporkan. YAML kosong atau bukan mapping adalah kesalahan input | Mudah dipakai di skrip; kesalahan input dibedakan dari gagal validasi | Keluaran JSON; satu kode keluar untuk semua kegagalan | PT 35 |
| 36 | Penulisan Artefak | `--out` wajib dan harus belum ada atau kosong. Artefak ditulis ke folder sementara lalu di-rename. Bila gagal, folder sementara dihapus | Tidak menimpa berkas pengguna; tidak ada hasil setengah jadi | Opsi `--force` untuk menimpa | PT 36 |
| 37 | Isi Kasus_Golden lain | Kasus selain `full`, `minimal`, dan `warn-latest-tag` memakai tag eksplisit selain `latest`. `warn-latest-tag` adalah spec sederhana dengan `tag: latest` eksplisit. Tidak ada kasus tambahan. `unknown-field` memakai `replicas.maximum` | Warning hanya muncul di kasus yang memang mengujinya | Tambah kasus golden | PT 37 |
| 38 | Isi folder `golden/` | Berkas di root `golden/` diabaikan. Berkas tak dikenal di folder kasus membuat kasus gagal. `case.yaml` ketat dengan `environment` dan `status` wajib. Warning tidak dibandingkan di Kasus_Negatif. Program eksternal yang tidak ada membuat Kasus_Positif gagal dengan pesan yang menyebut programnya | Gagal ke arah aman; salah ketik nama berkas tidak lolos diam-diam | Skip test bila alat tidak ada | PT 38 |
| 39 | Status tinjauan | Req 19.5 dan 19.6 dikonfirmasi. Status `reviewed` tidak otomatis kembali ke `draft` saat `expected/` berubah; peninjau mengaturnya lewat review PR | Platypus tidak mengubah status (Req 19.3) | Test yang mewajibkan status kembali ke `draft` | PT 39 |
| 40 | Nama key secret di Artefak lain | Tidak ada larangan tambahan. Nama key bukan nilai secret | Sederhana; invarian 1 menyangkut nilai | Larang nama key `secrets` di `overrides.argocd` dan `.gitlab-ci.yml` | PT 40 |
| 41 | Lingkup pengukuran performa | Target berlaku per kasus. Durasi diukur di dalam proses dari awal `evaluate` sampai Validator_Output selesai, tanpa start-up CLI dan pembacaan berkas. Runner `ubuntu-latest`. Diukur sekali per run. Timeout 60 detik per proses eksternal | Sesuai Req 21.2 | Termasuk start-up CLI; median beberapa kali ukur | PT 41 |
| 42 | Sumber hasil `helm lint` untuk laporan gate | Test chart di sesi pytest yang sama mencatat hasilnya, lalu hook `pytest_terminal_summary` membacanya | `helm lint` tidak dijalankan dua kali | Hook menjalankan `helm lint` sendiri | PT 42 |
| 43 | Cara menjalankan gate | Semua gate lewat `make test`: pytest lalu `coverage report` dengan `fail_under = 80` | Workflow cukup memanggil `make lint` dan `make test` | Target `make coverage` terpisah | PT 43 |
| T1 | Dependency manager dan build backend | pip dan venv bawaan Python, build backend setuptools, dependensi dev di `[project.optional-dependencies] dev`, tanpa lockfile di Fase 1. Dependensi runtime: pydantic, jsonschema, jinja2, ruamel.yaml, typer, yamllint. Rentang versi dipin saat implementasi | Tanpa alat tambahan | uv dengan `uv.lock`; Poetry; hatchling | Req bagian "Pilihan yang sengaja tidak ditetapkan" |
| T2 | Linter dan formatter Python | ruff untuk lint dan format, konfigurasi di `pyproject.toml` | Satu alat untuk dua fungsi | black dan flake8 | Req 1.7 |
| T3 | Pemeriksa tipe | Tidak ditambahkan di Fase 1 | Dependensi lebih sedikit; tidak diminta requirement | mypy atau pyright | - |
| T4 | Alat cakupan | coverage.py, cakupan baris, konfigurasi `[tool.coverage]` di `pyproject.toml` dengan `include` empat modul dan `fail_under = 80` | Tanpa plugin pytest tambahan | pytest-cov | Req 22.1, 22.2 |
| T5 | Pustaka PBT | Hypothesis dengan profil `ci`: `max_examples` minimal 100, `derandomize=True`, `deadline=None` | Pustaka PBT yang umum untuk Python dan pytest | Tidak ada pilihan setara yang umum | Testing Strategy |
| T6 | Letak folder tes | `tests/` di level atas repo. Ini folder level atas baru dan perlu persetujuan sesuai `structure.md` | Konvensi pytest; test tidak ikut wheel | `src/platypus_cd/**/tests` | Bagian 6 poin 10 |
| T7 | Bundel schema `kubeconform` | `schemas/kubeconform/<versi>-standalone-strict/` untuk Deployment, Service, Ingress, dan HorizontalPodAutoscaler, serta `schemas/kubeconform/crds/argoproj.io/application_v1alpha1.json`. Disalin manual dari proyek kubernetes-json-schema dan CRDs-catalog yang dirujuk dokumentasi kubeconform, dengan README berisi sumber, versi, dan lisensi. Subfolder baru di `schemas/` perlu persetujuan | Tidak membuat folder level atas baru; berjalan offline | Folder `vendor/` baru di level atas; di dalam `charts/` | Req 14.7; Bagian 6 poin 9 |
| T8 | Versi `helm`, `kubeconform`, `yamllint` dan instalasi di CI | `helm` dan `kubeconform` dipin saat implementasi, diunduh dari arsip rilis resmi dengan verifikasi SHA-256 di workflow sebelum jaringan diblokir. `yamllint` dipin sebagai dependensi Python. Versi dicatat di workflow dan README | Dapat diulang dan diaudit | Action pihak ketiga untuk memasang alat | Req 14 |
| T9 | Konfigurasi `yamllint` | Konstanta Python di `output_validator`: `extends: default`, `document-start` dan `line-length` dinonaktifkan, dikirim lewat `-d` | Tidak perlu berkas level atas baru | Berkas `.yamllint.yaml` di root | Req 14.1 |
| T10 | Mekanisme registrasi adapter | Tuple eksplisit di `adapters.builtin_adapters()`. Core menerima daftar Adapter sebagai argumen | Tanpa entry point; plugin SDK publik adalah pasca-MVP | Entry point lewat `importlib.metadata` | Req 8.5 |
| T11 | Format argumen CLI dan lokasi keluaran | Opsi bernama `--spec`, `--profile`, `--env`, `--out`, diperiksa sendiri agar semua yang kurang disebut. Typer tanpa pretty exceptions dan tanpa warna | Pesan argumen lengkap; traceback tidak membocorkan variabel lokal | Argumen posisi | Req 15, 16 |
| T12 | Cara memblokir jaringan di test offline | Di Linux CI, `make test` dijalankan lewat `sudo unshare --net` lalu kembali ke user runner. Fixture autouse menolak koneksi socket dari kode Python. Kelayakan `unshare` di runner diverifikasi saat implementasi | Juga menahan program eksternal, bukan hanya Python | `docker run --network none`; aturan iptables | Req 22.4, 22.8 |
| T13 | Letak modul Validator_Output | `platypus_cd.cli.output_validator` | Subpaket dibatasi `core`, `adapters`, `cli`; Validator_Output bukan Adapter | `platypus_cd.adapters.output_validation` | Req 1.12, 22.2 |
| T14 | Versi pustaka yang memengaruhi byte output | ruamel.yaml dan Jinja2 dipin pada rentang sempit. Kenaikan versi harus disertai golden yang tetap lolos atau diperbarui | Format dump bisa berubah antar versi pustaka | Rentang longgar | Invarian 7; Req 9.5 |
| T15 | `.gitignore` | Tambah `.gitignore` di level atas untuk venv, cache, dan data coverage. Berkas level atas baru, perlu persetujuan | Mencegah berkas lokal ter-commit | Tanpa `.gitignore` | `structure.md` |
| T16 | Lokasi chart dan schema saat CLI berjalan | `cli.resources` mencari naik dari lokasi paket sampai root checkout. Bila tidak ditemukan, Validator_Output mengembalikan Issue error. Pengemasan ke wheel ditunda ke Fase 5 | Fase 1 dijalankan dari checkout repo | Opsi `--resources-dir`; package data di wheel | Req 14.2, 14.7 |

Singkatan "PT n" berarti Pertanyaan terbuka nomor n di `requirements.md`.

## Hal yang perlu disetujui pengguna

Semua baris di [Tabel keputusan (menunggu persetujuan)](#tabel-keputusan-menunggu-persetujuan) menunggu persetujuan. Detail design yang bergantung pada baris tersebut, yaitu bagian bertanda `(K-n)` atau `(K-Tn)`, bersifat sementara sampai baris itu disetujui atau diganti.

Baris yang paling berdampak bila diubah:

- Lokasi baru yang perlu disetujui sesuai `structure.md`: `tests/` (T6), `schemas/kubeconform/` (T7), dan `.gitignore` (T15).
- Bentuk Helm values pada kasus selain `full` (1) dan semantik deep merge (2), karena keduanya menentukan isi `expected/` di semua Kasus_Positif.
- Parameter Environment di Kontrak_Adapter (23), karena mengubah sketsa kontrak di 4.2.
- Versi Kubernetes (7) dan versi alat (T8), yang angka pastinya dipin saat implementasi.
- Cara memblokir jaringan di CI (T12), yang kelayakannya di runner GitHub masih perlu diverifikasi saat implementasi.
