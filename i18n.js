(() => {
  const english = {
    '动态照片配对工具': 'Live Photo Pairing', 'Immich 媒体工具': 'Immich Media Tools',
    '管理动态照片与地点': 'Manage Live Photos and Locations',
    '为同名照片和视频创建配对信息，也可以使用 Petal Maps 预览并更新 Immich 中的地点。': 'Pair matching photos and videos, or preview and update Immich locations with Petal Maps.',
    '欢迎回来': 'Welcome back', '设置访问密码': 'Set an access password',
    '首次使用请设置密码，之后用它登录工具。': 'Set a password to sign in to this tool.',
    '输入访问密码，继续管理你的动态照片。': 'Enter your password to continue.',
    '访问密码': 'Password', '再次输入密码': 'Confirm password', '登录': 'Sign in', '设置密码并进入': 'Set password and continue',
    '逆地理编码': 'Reverse geocoding', '连接 Immich': 'Connect to Immich', 'Immich 已连接': 'Immich connected',
    '密码设置': 'Password settings', '退出': 'Sign out',
    '选择扫描范围': 'Choose scan scope', '扫描会包含所选目录下的子目录': 'Subfolders are included',
    '图库目录': 'Media folder', '图库根目录': 'Media root', '选择文件夹': 'Choose folder', '匹配范围': 'Matching scope',
    '仅同一文件夹': 'Same folder only', '照片和视频须在同一目录中': 'Photos and videos must be in the same folder',
    '允许跨文件夹': 'Allow different folders', '也包含同目录；多组同名文件需手动核对': 'Includes the same folder; review duplicate names manually',
    '扫描文件': 'Scan files',
    '只能选择容器已挂载的图库。跨目录配对时，照片和视频还需属于 Immich 的同一个外部图库。': 'Only mounted media folders are available. For cross-folder pairing, both files must belong to the same Immich external library.',
    '生成配对信息': 'Create pairing information', '核对画面并选中要处理的照片': 'Preview and select the pairs to process',
    '写入方式': 'Write mode', '写入媒体文件': 'Write to media files', '保留修改时间；支持 JPEG、HEIC、HEIF 与 MP4': 'Preserves modification time; supports JPEG, HEIC, HEIF and MP4',
    '单独生成 XMP': 'Create XMP sidecars', '不改写媒体，移动时需保留 XMP 文件': 'Leaves media unchanged; keep the XMP files when moving them',
    '指定 CID': 'Specify CID', '（可选，仅单组）': '(optional, one pair only)', '留空则自动生成 UUID': 'Leave blank to generate a UUID',
    '写入后自动关联到 Immich': 'Link in Immich after writing', '写入配对标识': 'Write pairing IDs', '停止后续处理': 'Stop remaining work',
    '内嵌方式会修改媒体内容，但会保留原来的修改时间。已有配对标识、不支持的结构及部分已有 XMP 的文件会跳过。连接 Immich 后可直接关联，不触发逆地理编码。': 'Embedded mode modifies media while preserving modification times. Existing identifiers, unsupported structures and some files with XMP are skipped. Linking in Immich does not trigger reverse geocoding.',
    '提取鸿蒙 4.2 及之前的动态照片': 'Extract moving photos from HarmonyOS 4.2 and earlier', '从 JPEG 中提取照片和视频并写入相同的配对标识': 'Extract the photo and video from a JPEG and give both the same pairing ID',
    '使用上方选择的图库目录。原文件保持不变，结果保存在同目录的 Immich-Moving-Photos 文件夹中；请先预览并选择。': 'Uses the selected media folder. The original is unchanged; results are saved in the Immich-Moving-Photos folder alongside it. Preview and select files first.',
    '查找合体照片': 'Find combined photos', '提取所选照片': 'Extract selected photos', '预览照片和视频': 'Preview photo and video', '正在提取…': 'Extracting…',
    '将所选合体照片提取到新文件夹，原文件保持不变。继续吗？': 'Extract the selected photos to new folders without changing the originals?',
    '输出目录已存在，请检查后再处理': 'The output folder already exists; check it before retrying',
    '文件名应为 IMG_日期_时间[_数字].jpg': 'The filename must be IMG_date_time[_number].jpg',
    '没有找到支持的 LIVE_ 合体照片数据': 'No supported LIVE_ combined-photo data was found',
    '操作日志': 'Activity log', '记录本次扫描、处理与地点更新': 'Scan, processing and location updates', '清空': 'Clear', '暂无日志': 'No activity yet',
    '配对结果': 'Matching pairs', '展开每组可预览照片和视频': 'Expand a pair to preview its photo and video', '等待扫描': 'Waiting for scan',
    '选择可处理项': 'Select eligible pairs', '取消选择': 'Clear selection', '关联所选到 Immich': 'Link selected in Immich',
    '选择文件夹并开始扫描': 'Choose a folder and scan', '匹配的照片和视频会显示在这里': 'Matching photos and videos will appear here',
    '浏览 NAS 中已挂载的图库目录。': 'Browse mounted media folders on the NAS.', '返回上一级': 'Parent folder', '取消': 'Cancel', '关闭': 'Close', '选择当前文件夹': 'Select this folder',
    '修改访问密码': 'Change access password', '修改后其他已登录的会话将退出。': 'Other sessions will be signed out.',
    '当前密码': 'Current password', '新密码': 'New password', '再次输入新密码': 'Confirm new password', '保存密码': 'Save password',
    '连接后可直接关联选中的照片和视频，不会启动全库扫描。': 'Link selected photos and videos without starting a full library scan.',
    'Immich 地址': 'Immich URL', '例如 http://192.168.1.10:2283': 'For example, http://192.168.1.10:2283', '邮箱': 'Email', 'Immich 密码': 'Immich password',
    '通常无需填写图库路径。首次关联时会查找已导入的同名文件并校验内容；密码只用于本次登录，不写入配置文件。': 'The library path is usually detected automatically. The first link checks imported files by name and content; your password is not saved to the configuration.',
    '手动指定图库路径（可选）': 'Specify library path manually (optional)', 'Immich 中的图库根目录': 'Library root in Immich', '例如 /photos': 'For example, /photos',
    '填写 Immich 容器中与本工具 /media 对应的路径。': 'Enter the path in the Immich container corresponding to /media in this tool.',
    '断开连接': 'Disconnect', '连接': 'Connect',
    'Petal Maps 逆地理编码': 'Petal Maps reverse geocoding', '为选中的照片或视频预览地点，再写回 Immich。': 'Preview locations for selected media, then update Immich.',
    '先连接 Immich。与 Immich 放在同一个 Compose 项目时可自动使用数据库配置；只处理当前账户。每个不同坐标会调用 Petal Maps 并消耗相应额度。': 'Connect to Immich first. A shared Compose project can provide database settings automatically. Only the current account is processed; each distinct coordinate uses a Petal Maps request.',
    '数据库连接设置': 'Database settings', '数据库主机': 'Database host', '端口': 'Port', '用户名': 'Username', '数据库名': 'Database name', '数据库密码': 'Database password',
    '已通过 Compose 配置时可留空': 'Leave blank if configured in Compose', '连接数据库': 'Connect database', '数据库未连接': 'Database disconnected', '数据库已连接': 'Database connected',
    '数据库连接失败': 'Database connection failed', '数据库连接状态不可用': 'Database status unavailable', '尚未连接': 'Not connected',
    '填写可调用逆地理编码的 Key': 'Enter a key with reverse geocoding access', '保存': 'Save',
    '填写后自动保存到容器的持久化目录': 'Saved automatically to the persistent container directory',
    '需要自行提供有逆地理编码权限的 API Key。没有 Key？可在支持 Skills 的 AI 助手中安装并运行': 'Provide your own API key with reverse geocoding access. Need a key? Install and run',
    '，按引导申请并配置；请在本页输入 Key。': ' in an AI assistant that supports Skills, then follow its guidance to obtain and configure a key. Enter the key here.',
    'Key 已保存，留空即可使用；填写新 Key 可替换': 'Key saved; leave blank to use it, or enter a new one to replace it',
    '处理范围': 'Scope', '当前账户的全部媒体': 'All media in this account', '主界面选择的文件夹及子目录': 'Selected folder and subfolders',
    '读取带坐标的媒体': 'Load media with coordinates', '全选本页': 'Select this page', '上一页': 'Previous', '下一页': 'Next',
    '读取媒体后在此选择要处理的项目': 'Load media to select items here', '预览新地点': 'Preview locations', '停止预览': 'Stop preview', '写回已预览的地点': 'Apply previewed locations',
    '只更新数据库中的国家、省和城市，不改照片、视频或文件修改时间，也不启动全图库作业。之后若重新提取元数据，服务器可能再次覆盖这些地点。': 'Only country, state and city in the database are updated. Media files and modification times are unchanged, and no full-library job is started. A later metadata extraction may overwrite these locations.',
    '两次输入的密码不一致。': 'Passwords do not match.', '两次输入的新密码不一致。': 'New passwords do not match.',
    '正在连接…': 'Connecting…', '正在读取…': 'Loading…', '正在读取元数据…': 'Loading metadata…', '正在扫描…': 'Scanning…',
    '正在保存 Key…': 'Saving key…', '正在写入…': 'Writing…', '当前目录没有子文件夹': 'No subfolders in this folder',
    '没有找到符合条件的照片和视频': 'No matching photos and videos found', '照片': 'Photo', '视频': 'Video', '照片预览': 'Photo preview',
    '已有 XMP，已跳过': 'Existing XMP; skipped', '已有配对标识，可直接关联到 Immich': 'Existing pairing ID; can be linked in Immich',
    '上次写入中断：请核对并重新选择这组文件执行写入以恢复': 'Previous write was interrupted; review and select this pair again to recover',
    '同名候选不止一组，请逐一核对': 'Multiple candidates share this name; review each pair',
    '预览照片和视频 · 查看元数据': 'Preview photo and video · View metadata',
    '当前浏览器无法预览此图片格式。': 'This browser cannot preview this image format.', '当前浏览器无法播放此视频格式。': 'This browser cannot play this video format.',
    '请先选择文件。': 'Select files first.', '手动指定 CID 时只能选择一组。': 'A custom CID can only be used for one pair.',
    '已停止后续处理。': 'Remaining work stopped.', '已停止后续处理': 'Remaining work stopped', '本次处理结束': 'Processing finished',
    '地点数据库已连接': 'Location database connected', '地点数据库连接失败，请检查连接设置': 'Location database connection failed; check settings',
    '请填写数据库连接信息': 'Enter database connection details', '请填写 API Key 并选择媒体。': 'Enter an API key and select media.',
    '请先选择并预览媒体。': 'Select and preview media first.', '本页没有带坐标的媒体': 'No media with coordinates on this page',
    '已停止后续预览。': 'Remaining previews stopped.', '预览完成，请核对地点后再写回。': 'Preview complete; review locations before applying.',
    '未设置': 'Not set', '未读到': 'Not available', '无': 'None', '请求失败': 'Request failed', '无法连接服务，请检查网络。': 'Cannot reach the service; check the network.',
    '密码不正确': 'Incorrect password', '当前密码不正确': 'Incorrect current password', '请输入有效的密码': 'Enter a valid password',
    '请登录': 'Please sign in', '请先连接 Immich': 'Connect to Immich first', '请先连接 Immich 和数据库': 'Connect to Immich and the database first',
    '请先连接 Immich，或关闭自动关联': 'Connect to Immich or disable automatic linking',
    '连接数据库失败，请检查地址、账号、密码及网络': 'Database connection failed; check the address, credentials and network',
    '数据库操作失败，请检查 Immich 版本及数据库权限': 'Database operation failed; check the Immich version and database permissions',
    '数据库中找不到当前 Immich 账号，请确认连接的是对应服务器': 'The current Immich account was not found in this database',
    '请填写完整的数据库连接信息': 'Enter complete database connection details', '数据库端口无效': 'Invalid database port',
    '请填写 Petal Maps API Key': 'Enter a Petal Maps API key', '请填写有效的 Petal Maps API Key': 'Enter a valid Petal Maps API key',
    '无法连接 Immich，请检查地址及网络': 'Cannot connect to Immich; check its address and the network',
    '请输入有效的 Immich 地址': 'Enter a valid Immich URL', '请填写 Immich 邮箱和密码': 'Enter the Immich email and password',
    '请选择目录': 'Select a folder', '请选择有效的图库目录': 'Select a valid media folder', '路径必须位于挂载的图库内': 'The path must be inside the mounted media folder',
    '不支持通过符号链接访问媒体': 'Media cannot be accessed through symbolic links', '照片和视频必须是主文件名相同的受支持文件': 'Photo and video must be supported files with the same base name',
    '原文件已包含 XMP，暂不支持内嵌写入': 'Embedded writing is not supported for this existing XMP',
    '原文件已有 ContentIdentifier 或 MediaGroupUUID，未写入': 'The file already has a ContentIdentifier or MediaGroupUUID',
    '已有 XMP，未写入': 'XMP already exists; nothing written', '视频存在多个硬链接，不能安全内嵌': 'The video has multiple hard links and cannot be modified safely',
    '照片的文件所有者或硬链接不适合安全内嵌': 'The photo owner or hard links do not permit safe embedded writing',
    'HEIC/HEIF 内嵌写入需要 ExifTool 13.49 或更新版本': 'Embedded HEIC/HEIF writing requires ExifTool 13.49 or newer',
    '无法写入 HEIC/HEIF 元数据': 'Cannot write HEIC/HEIF metadata', '无法读取原始文件的元数据': 'Cannot read metadata from the original files',
    '照片和视频在 Immich 中不属于同一个外部图库': 'The photo and video are not in the same Immich external library',
    '照片已关联其他视频，请先在 Immich 中确认': 'The photo is already linked to another video; check it in Immich',
    'Petal Maps 没有返回地点': 'Petal Maps returned no location', 'Petal Maps 未返回国家、省或城市': 'Petal Maps returned no country, state or city',
    '无法连接 Petal Maps 或解析响应': 'Cannot connect to Petal Maps or parse the response', '照片坐标或地址已发生变化，请重新预览': 'Coordinates or location changed; preview again',
  };

  const rules = [
    [/^已选择 (\d+) 组$/, m => `${m[1]} ${m[1] === '1' ? 'pair' : 'pairs'} selected`],
    [/^找到合体照片：(\d+)(.*)$/, m => `Combined photos found: ${m[1]}${m[2]}`],
    [/^(\d+) 组$/, m => `${m[1]} pairs`],
    [/^(\d+) 个文件夹$/, m => `${m[1]} folders`],
    [/^图库 \/ (.*)$/, m => `Media / ${m[1]}`],
    [/^找到 (\d+) 组，跳过 (\d+) 组存在多个候选的文件。(.*)$/, m => `Found ${m[1]} pairs; skipped ${m[2]} ambiguous groups. ${translate(m[3])}`],
    [/^找到 (\d+) 组，(\d+) 个文件名存在多个候选。(.*)$/, m => `Found ${m[1]} pairs; ${m[2]} names have multiple candidates. ${translate(m[3])}`],
    [/^结果已达到上限，请选择更小的目录。$/, () => 'Result limit reached; choose a smaller folder.'],
    [/^开始扫描：(.*)$/, m => `Scanning: ${m[1]}`],
    [/^开始处理 (\d+) 组媒体（(.*)）$/, m => `Processing ${m[1]} pairs (${translate(m[2])})`],
    [/^开始关联 (\d+) 组媒体$/, m => `Linking ${m[1]} pairs`],
    [/^开始预览 (\d+) 项地点$/, m => `Previewing ${m[1]} locations`],
    [/^正在处理 (\d+)\/(\d+)…$/, m => `Processing ${m[1]}/${m[2]}…`],
    [/^正在预览 (\d+) \/ (\d+)…$/, m => `Previewing ${m[1]} / ${m[2]}…`],
    [/^第 (\d+) 页 · (\d+) 项$/, m => `Page ${m[1]} · ${m[2]} items`],
    [/^写入完成：(\d+) 项成功，(\d+) 项未写入。$/, m => `Update complete: ${m[1]} succeeded, ${m[2]} not updated.`],
    [/^将所选 (\d+) 组照片和视频关联到 Immich，请确认配对正确。$/, m => `Link ${m[1]} selected pairs in Immich? Confirm that each pair belongs together.`],
    [/^将为 (\d+) 组文件(写入文件内|创建 XMP 侧车)。请确认每组照片和视频属于同一张动态照片。$/, m => `${m[2] === '写入文件内' ? 'Write to media files' : 'Create XMP sidecars'} for ${m[1]} pairs? Confirm that each photo and video belongs together.`],
    [/^将把 (\d+) 项的预览地点写入 Immich 数据库，确认继续？$/, m => `Apply previewed locations to ${m[1]} items in the Immich database?`],
    [/^已连接，图库路径：(.*)$/, m => `Connected, library path: ${translate(m[1])}`],
    [/^(.+?): 已写入 (.*)$/, m => `${m[1]}: wrote ${m[2].replace('，已关联', ', linked').replace('；关联失败：', '; link failed: ')}`],
    [/^(.+?): 跳过：(.*)$/, m => `${m[1]}: skipped: ${translate(m[2])}`],
    [/^(扫描失败|处理已中断|地点写入失败|地点预览失败)：(.*)$/, m => `${({'扫描失败':'Scan failed','处理已中断':'Processing interrupted','地点写入失败':'Location update failed','地点预览失败':'Location preview failed'})[m[1]]}: ${translate(m[2])}`],
    [/^当前：(.*)　·　坐标：(.*)$/, m => `Current: ${translate(m[1])} · Coordinates: ${m[2]}`],
    [/^预览：(.*)$/, m => `Preview: ${translate(m[1])}`],
  ];
  let language = 'zh';
  try { if (localStorage.getItem('mediaToolsLanguage') === 'en') language = 'en'; } catch (_) {}
  const textState = new WeakMap(), attributeState = new WeakMap();

  function translate(value) {
    if (!value) return value;
    if (value.includes('\n')) return value.split('\n').map(translate).join('\n');
    const timestamp = value.match(/^(\[[^\]]+\] )(.*)$/);
    if (timestamp) return timestamp[1] + translate(timestamp[2]);
    const trimmed = value.trim();
    if (Object.hasOwn(english, trimmed)) return value.replace(trimmed, english[trimmed]);
    for (const [pattern, convert] of rules) {
      const match = trimmed.match(pattern);
      if (match) return value.replace(trimmed, convert(match));
    }
    return value;
  }

  function renderText(node) {
    const parent = node.parentElement;
    if (!parent || parent.closest('script, style, .file-name, .folder-entry') || parent.classList.contains('file-path')) return;
    let state = textState.get(node);
    if (!state || node.data !== state.rendered) state = { source: node.data, rendered: node.data };
    const next = language === 'en' ? translate(state.source) : state.source;
    state.rendered = next; textState.set(node, state);
    if (node.data !== next) node.data = next;
  }

  function renderAttribute(element, name) {
    if (!element.hasAttribute(name)) return;
    const current = element.getAttribute(name), states = attributeState.get(element) || {};
    let state = states[name];
    if (!state || current !== state.rendered) state = { source: current, rendered: current };
    const next = language === 'en' ? translate(state.source) : state.source;
    state.rendered = next; states[name] = state; attributeState.set(element, states);
    if (current !== next) element.setAttribute(name, next);
  }

  function render(node) {
    if (node.nodeType === Node.TEXT_NODE) return renderText(node);
    if (node.nodeType !== Node.ELEMENT_NODE || /^(SCRIPT|STYLE)$/.test(node.tagName)) return;
    for (const name of ['placeholder', 'aria-label', 'alt']) renderAttribute(node, name);
    for (const child of node.childNodes) render(child);
  }

  function setLanguage(value) {
    language = value;
    try { localStorage.setItem('mediaToolsLanguage', value); } catch (_) {}
    document.documentElement.lang = value === 'en' ? 'en' : 'zh-CN';
    document.querySelectorAll('[data-language]').forEach(button => { button.textContent = value === 'en' ? '中文' : 'English'; });
    render(document.documentElement);
  }

  window.translateMessage = value => language === 'en' ? translate(value) : value;
  document.querySelectorAll('[data-language]').forEach(button => button.addEventListener('click', () => setLanguage(language === 'en' ? 'zh' : 'en')));
  new MutationObserver(records => records.forEach(record => {
    if (record.type === 'characterData') renderText(record.target);
    else if (record.type === 'attributes') renderAttribute(record.target, record.attributeName);
    else record.addedNodes.forEach(render);
  })).observe(document.documentElement, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ['placeholder', 'aria-label', 'alt'] });
  setLanguage(language);
})();
