# LibreTV 自动合并源

把 10 份 LibreTV 订阅源合并成一份，每 6 小时自动测活、剔除失效源、重新生成 `merged.json`。

订阅地址固定不变，内容自动更新。

## 订阅地址

```
https://cdn.jsdelivr.net/gh/你的GitHub用户名/libretv-merge@main/merged.json
```

把 `你的GitHub用户名` 换成你自己的即可。备用地址（jsdelivr 挂了时用）：

```
https://raw.githubusercontent.com/你的GitHub用户名/libretv-merge/main/merged.json
```

## 在 LibreTV 里怎么用

设置 → 源管理 → 数据源订阅 → 粘贴上面的地址 → 订阅。

## 它做了什么

1. 拉取 10 份上游订阅（e915779、Shupian、LunaTV、haojun、ljfbin2、baihao、静观TV、gao 等）
2. 按「主机名 + 路径」去重（`http` 和 `https` 双份只留一个）
3. 并发实测每个点播源：请求 `?ac=videolist&pg=1`，返回非空列表才算存活
4. 直播源拉 M3U 前 4KB，含 `#EXTM3U` 才算可用
5. 成人站自动标记 `isAdult` 并排到列表末尾
6. 输出符合 LibreTV-SourceList 格式的 `merged.json`

## 安全阀

如果某次运行时存活源少于 15 个（通常是网络抖动或上游集体抽风），脚本会**退出失败、不覆盖旧文件**，保证订阅地址上永远有一份能用的列表。

## 手动跑一次

仓库页面 → Actions → 「更新合并源」→ Run workflow。

或者本地：

```bash
python scripts/build.py
```

只用标准库，不需要装任何依赖。

## 文件说明

| 文件 | 作用 |
|---|---|
| `scripts/build.py` | 构建脚本 |
| `.github/workflows/build.yml` | 定时任务 |
| `merged.json` | 生成结果（订阅用的就是这个） |

## 注意

- 上游采集站的接口寿命通常只有几周到几个月，失效是常态，不用慌
- 每 6 小时跑一次，一个月约 360 分钟 Actions 额度；**public 仓库完全免费**
- jsdelivr 对 `@main` 有约 12 小时缓存，和 6 小时的更新频率基本匹配
- 脚本不生成、不存储任何视频内容，只是聚合公开的采集接口地址
