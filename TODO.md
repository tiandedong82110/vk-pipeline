# vk-pipeline TODO

## ✅ 已完成
- [x] CloakBrowser 集成迁移（2026-06-17）
  - 重写 src/extract/extractor.py 使用 Playwright 模式
  - 新增 CloakBrowserConfig 配置类
  - 安装 cloakbrowser 0.3.31 成功
  - 所有模块导入测试通过
- [x] **SSL 证书验证修复**
  - 在 _get_browser() 中设置 SSL_CERT_FILE 指向 certifi 的 CA bundle
  - 移除了有问题的 PYTHONHTTPSVERIFY=1 硬编码
  - 语法检查和导入测试均通过

## 🔄 进行中
- [ ] 测试 CloakBrowser 实际搜索功能

## 📋 待办
- [ ] 测试 live 直播功能（不受影响）
- [ ] 性能基准测试
- [ ] 错误处理和日志完善
