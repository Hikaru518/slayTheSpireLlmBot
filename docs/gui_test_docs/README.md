### 1. 这个文件夹的用途

`docs/gui_test_docs/` 用于存放 **GUI 手动测试说明**，帮助你在每个迭代版本中快速启动当前 GUI、注入测试输入、并按 checklist 验证功能是否符合预期。

### 2. 文件列表与每个文件的作用

- **`v0.1-gui-manual-test.md`**：v0.1 版本 GUI 的手动测试说明与 checklist（当前覆盖 T5：State JSON Tab + 状态接收刷新，GUI 入口为 `run_gui.py`）。

### 3. 如何新增后续版本的测试文档（命名约定）

- **命名建议**：`vX.Y-gui-manual-test.md`
  - 例：`v0.2-gui-manual-test.md`
- **内容建议**：沿用统一结构（目标与范围 / GUI 布局现状 / 启动方式 / 预期内容 / checklist），方便跨版本对比。
