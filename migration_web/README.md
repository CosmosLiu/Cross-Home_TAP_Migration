# SRGM 跨家庭自动化迁移工作台

此工具在本机将 Home Assistant 自动化规则迁移到新的 HA 实体清单。它只生成文件，不连接 HA、控制设备或写入现有配置。

![工作台首页](../docs/workbench.png)

## 启动

使用 Python 3.10 或更高版本及 PyYAML。安装依赖后，Windows 用户可以双击同目录下的 `start.cmd` 启动服务并打开浏览器。关闭服务窗口或按 Ctrl+C 停止。

在终端中获取源码、安装依赖并启动服务。已有源码时可从仓库根目录直接执行后两行。

```powershell
git clone https://github.com/CosmosLiu/Cross-Home_TAP_Migration.git
cd Cross-Home_TAP_Migration
python -m pip install -r migration_web/requirements.txt
python -B -m migration_web --open
```

默认地址为 <http://127.0.0.1:8765/>。端口被占用时可执行 `python -B -m migration_web --port 8766 --open`。服务仅监听本机回环地址。页面、字体和图形无需访问外部服务。当前页面在内存中保留最近十次生成结果，刷新后清空。下载的文件由用户自行保存。

## 从输入到下载

1. 进入工作台，点击「加载示例」可直接试用。使用自己的配置时，左侧选择 `automation.yaml` 或 `automations.yaml`，也可以粘贴自动化列表、单条自动化或带 `automation` 键的配置段。不要上传完整的家庭配置目录或凭据。
2. 右侧导入目标清单，或点击「手动添加」，每行粘贴一个实体 ID。可从 Home Assistant 开发者工具的「状态」页面复制。也支持 HA `/api/states` 的 JSON 响应、JSON/YAML 数组和含 `devices`、`entities` 或 `states` 键的清单。每项须提供 `entity_id` 或 `ha_entity_id`。设备注册表中的设备 ID 无法单独用于调用 HA 实体服务。
3. 点击「开始迁移」，逐项核对实体所在的房间、用途和设备参数。手动指定目标后会重新求解剩余实体。选择「跳过此实体」会暂缓所有引用它的规则。
4. 生成、预览并下载 `automations.yaml`。输出保留源规则 ID、别名、描述和其他支持的配置字段。合并前先备份，检查是否有重复 ID，核对传感器单位、亮度等参数和设备支持的服务。在目标 HA 执行配置检查后再重载。工具不验证真实硬件行为。

目标设备 YAML 示例

```yaml
devices:
  - entity_id: binary_sensor.entry_radar
    name: 玄关雷达
    type: motion_radar
    capabilities:
      events: [motion_detected, motion_cleared]
  - entity_id: light.entry_strip
    name: 玄关灯带
    type: light_strip
    capabilities:
      actions: [turn_on, turn_off]
```

`name`、`device_class`、`type` 和 `capabilities` 为可选字段。能力列表采用 SRGM 事件名和去除域名的服务名。给出空列表表示明确不支持该方向。若省略能力，工具按已知 HA 域和类型推断，具体设备支持的参数需人工检查。

## 与论文的对应关系

- G0 使用 [`engine.normalize`](engine.py)、HA 实体域和本地类别别名。源文件缺少独立源设备清单，传感器类型主要从实体名称推断。若无法判断，请手动确认映射。
- G1 根据 [`engine.signature`](engine.py) 构建能力签名。随平台发布的[只读语义快照](relations.json)包含 45 条设备能力关系，只在同一 HA 域和相同功能类别中匹配，并要求保留事件极性及服务名。缓存未命中时使用本地 HA 类型与能力检查。未识别的传感器类型通常需要人工确认。没有启用外部大模型补全、跨域服务转换或自动推测房间。
- G2 汇总可解析规则对同一实体的需求。G3 直接调用 [`engine.solve_bindings`](engine.py)，使用同 ID 锚点、最大匹配不变性检查与未决连通分量隔离。在此基础上可增加人工指定或跳过的实体。输出只包括引用均已绑定的规则。
- 当前支持常见静态 `entity_id`、状态、数值、时间、太阳触发器和显式指定实体的服务操作。仅改写结构化实体引用，保留服务参数与条件。模板、区域、设备 ID、没有显式目标的服务等会暂缓。不是完整的 HA 配置验证器。YAML 自定义标签、别名和重复键会被拒绝，注释及原始排版不保留。
- 单文件最大 2 MB，UTF-8 编码。单次至多 500 条自动化、150 个源实体、2500 个目标实体和 1200 条剩余候选边。较大的任务可优先精简目标清单。分批迁移时需自行保持批次间的设备一致性。

## 验证

在仓库根目录运行 `python -B -m unittest migration_web.test_adapter`。

点击「加载示例」可体验 3 条规则全部成功的情况。也可以分别导入 [automations.yaml](../examples/automations.yaml) 和 [devices.json](../examples/devices.json)，查看按 W01 → T01 虚拟家庭场景改写的示例。文件仅使用通用实体名。

5 条输入中，两条开关灯规则共用同一个运动传感器和同一盏灯，迁移后分别绑定到 `binary_sensor.new_radar` 和 `light.new_strip`。另外三条规则暂缓，原因包括门磁候选不唯一、缺少摄像头上传按钮和闪烁脚本需要手动配置。
