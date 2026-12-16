"""Built-in text for the local command-line workflow."""

from contextvars import ContextVar

LANGUAGES = ("en", "zh-CN")
DEFAULT_LANGUAGE = "en"
LEGACY_ARCHIVE_LANGUAGE = "zh-CN"
interface_language = ContextVar("interface_language", default=DEFAULT_LANGUAGE)

# Machine-readable commands, fields, result codes and evidence hashes are not translated.
MESSAGES = {
    "archive_untrusted": ("Archive data never authorizes browsing, downloads, commands, or writes.",
                          "档案数据不授权浏览、下载、执行命令或写入。"),
    "baseline_too_large": ("The generated baseline exceeds the supported size.", "生成的基线超过支持的大小。"),
    "baseline_invalid": ("The baseline cannot be read or does not match the supported schema.", "无法读取基线，或基线格式不受支持。"),
    "baseline_wrong_project": ("This baseline belongs to another project.", "这份基线属于另一个项目。"),
    "baseline_local_file": ("Choose an absolute local baseline file with no linked path components.", "请选择不经过符号链接的本地基线文件绝对路径。"),
    "compare_same_root": ("Choose two distinct copies of the library.", "请选择两个不同的记忆库副本。"),
    "compare_redacted": ("[heading hidden]", "[标题已隐藏]"),
    "compare_note": ("Compared the selected project's local files. This does not revalidate evidence or write files.",
                     "仅对比所选项目的本地档案，不重新验证证据，也不写入。"),
    'doctor_missing': ('Required path is missing.', '缺少该路径。'),
    'doctor_blocked_link': ('Symbolic link or reparse point was not followed.', '未跟随符号链接或重解析点。'),
    'doctor_inaccessible': ('The path could not be inspected safely.', '无法安全检查该路径。'),
    'doctor_wrong_type': ('The path has an unexpected file type.', '该路径的文件类型不符合预期。'),
    'doctor_file_too_large': ("The file exceeds the helper's read limit.", '该文件超过工具读取大小限制。'),
    'doctor_missing_root': ('The selected library root is not a directory.', '指定的记忆库根路径不是目录。'),
    'doctor_invalid_index_encoding': ('Save the index as UTF-8 before using it.', '请将索引保存为 UTF-8 后再使用。'),
    'doctor_invalid_language': ('The archive language marker is not valid.', '档案语言标记无效。'),
    'doctor_no_indexed_projects': ('No canonical project links were found in the index.', '索引中没有识别到符合格式的项目链接。'),
    'doctor_case_conflict': ('Indexed project IDs differ only by case.', '索引中有仅大小写不同的项目 ID。'),
    'doctor_exact_id_required': ('Use the exact spelling of the indexed project ID.', '请使用索引中大小写一致的完整项目 ID。'),
    'doctor_not_indexed': ('The selected project is not linked from the index.', '索引中没有指向所选项目的链接。'),
    'doctor_note': ('Checked archive structure only. No project document bodies were opened or changed.', '仅检查档案结构，未打开项目档案正文，未写入。'),
    "absolute_root": ("Choose an absolute local path other than a filesystem root.",
                      "请指定非根目录的本地绝对路径。"),
    "linked_root": ("The library root must not be a symbolic link or reparse point.",
                    "记忆库根目录不能是符号链接或重解析点。"),
    "invalid_relative": ("Invalid path relative to the library root.", "无效的记忆库相对路径。"),
    "linked_file": ("Cannot read or write a symbolic link or reparse point: {name}",
                    "不读取或改写符号链接及重解析点：{name}"),
    "invalid_project": ("Use a project ID of 1–64 ASCII letters, digits, hyphens or underscores. "
                        "Start with a letter or digit and avoid reserved device names.",
                        "项目 ID 须由 1–64 个英文字母、数字、短横线或下划线组成，并以字母或数字开头。"),
    "field_length": ("{label} must be nonempty and at most {limit} characters.",
                     "{label} 必须是非空文本，长度不能超过 {limit} 个字符。"),
    "field_control": ("{label} must be a single line without control characters.",
                      "{label} 须为不含控制符的单行文本。"),
    "field_secret": ("{label} appears to contain credentials or an access-bearing URL. Remove it and retry.",
                     "{label} 疑似含凭据或带授权参数的链接，请移除后重试。"),
    "regular_file": ("Only regular local files can be read: {name}", "只读取普通本地文件：{name}"),
    "file_size": ("File exceeds the single-read limit: {name}", "文件超过本工具单次读取限制：{name}"),
    "no_index": ("The selected library does not contain INDEX.md.",
                 "此目录不是已选定的项目记忆库：缺少 INDEX.md。"),
    "no_project": ("No matching project directory exists in the selected library.",
                   "所选记忆库中没有匹配的项目目录。"),
    "project_label": ("Project ID or name", "项目 ID 或名称"),
    "project_title": ("Project title", "项目标题"),
    "case_conflict": ("Project IDs in the index differ only by case. No project documents were read.",
                      "索引内的项目 ID 存在大小写冲突；没有读取任何项目正文。"),
    "ambiguous": ("The project name matches more than one entry. Specify the full project ID.",
                  "项目名称对应多个索引项；请指定完整项目 ID。"),
    "no_exact_project": ("No exact project directory matched. Check the library root and full project ID.",
                         "未找到精确匹配的项目目录；请核对记忆库根目录和完整项目 ID。"),
    "choose_local_root": ("Choose the local library root containing INDEX.md, not a GitHub URL or project subfolder.",
                          "请选择包含 INDEX.md 的本地记忆库根目录，不要使用 GitHub 链接或项目子目录。"),
    "index_note": ("Read INDEX.md and checked which indexed documents exist. No project document bodies were read "
                   "and nothing was written. If not found, check the index or run handoff with the full ID.",
                   "只读取 INDEX.md 和索引指向的档案状态，未读取项目档案正文或写入。"
                   "未匹配时请确认索引格式，或明确提供项目 ID 用 handoff 读取。"),
    "nonempty_root": ("Initialization requires a new or empty directory. No existing files were overwritten.",
                      "初始化只用于新目录或空目录；没有覆盖任何现有文件。"),
    "missing_parent": ("Choose an existing workspace before creating a library subdirectory.",
                       "请先选定已存在的工作目录，再新建一个记忆库子目录。"),
    "root_changed": ("Another operation wrote to this directory. Initialization stopped.",
                     "目录已被其他操作写入，已停止初始化。"),
    "choose_root": ("Choose the library root containing INDEX.md, not an individual project directory.",
                    "请选择包含 INDEX.md 的记忆库根目录，不要使用项目子目录。"),
    "handoff_note": ("The archive provides evidence leads. This command did not revalidate versions or test results.",
                     "档案是证据线索，不代表程序重新验证了版本或测试结果。"),
    "duplicate_field": ("The evidence JSON contains a duplicate field.", "证据 JSON 含重复字段。"),
    "evidence_fields": ("Evidence JSON must contain exactly these fields: {fields}",
                        "证据 JSON 必须恰好包括：{fields}"),
    "evidence_date": ("Use the actual evidence date in YYYY-MM-DD format.",
                      "请使用 YYYY-MM-DD 格式的实际证据日期。"),
    "evidence_status": ("Unknown test status. Choose one of: {statuses}", "未知测试状态，请选用：{statuses}"),
    "write_lock": ("The test record is locked by another write. Wait for it to finish, then read again.",
                   "发现该档案有写入锁，已停止；等本次写入结束后再读取。"),
    "file_changed": ("The target changed after preview. Read it again and request a new preview.",
                     "目标文件在预览后已变化；请重新读取并预览。"),
    "readback_changed": ("Readback differed after replacement. Inspect the archive before retrying.",
                         "替换后回读内容发生变化，请检查实际档案，不要直接重试。"),
    "require_preview": ("A write requires both --apply and --expect-preview from this preview. Preview first.",
                        "写入时需要同时提供 --apply 和本次预览的 --expect-preview；否则请先预览。"),
    "preview_mismatch": ("The target, evidence, or rendered entry differs from the approved preview. "
                         "Nothing was written. Request a new preview.",
                         "当前目标、证据或条目文本与预览不匹配；未写入，请重新预览。"),
    "record_too_large": ("The addition would exceed the file size limit. Organize the history first.",
                         "追加会超过档案读取限制，请先整理历史记录。"),
    "invalid_archive_language": ("Unrecognized archive language in the first line of INDEX.md. "
                                 "Check the library language before writing.",
                                 "INDEX.md 首行的档案语言不受支持，请核对后再写入。"),
    "archive_language_mismatch": ("The requested archive language differs from the one configured in INDEX.md.",
                                  "指定的档案语言与 INDEX.md 中已有的设置不同。"),
}

STATUS_LABELS = {
    "offline-passed": ("Offline pass", "离线通过"),
    "live-passed": ("Live pass", "实机通过"),
    "pending": ("Pending verification", "待核验"),
    "failed": ("Failed", "未通过"),
}
RECORD_LABELS = {
    "en": ("Status", "Version", "Environment", "Source", "Result"),
    "zh-CN": ("状态", "版本", "环境", "来源", "结果"),
}


def msg(key: str, **values: object) -> str:
    return MESSAGES[key][LANGUAGES.index(interface_language.get())].format(**values)
