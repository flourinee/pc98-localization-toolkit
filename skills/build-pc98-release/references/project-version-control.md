# 汉化工程 Git／SVN 版本管理

`enable_project_vcs` 默认关闭。启用后总控复用或初始化项目仓库，`project_vcs_backend` 可选 `auto`、`git` 或 `svn`。在 `project.version_control` 和工程根目录的 `.pc98-vcs.json` 中核对实际结果。

```json
"run_options": {"enable_project_vcs": true}
```

backend 在 build-pc98-release 的 options 中设置。初始化时显式提供工程根目录；未提供时使用项目清单所在目录：

```sh
python scripts/project_manifest.py init --manifest work/game/project.json --name GAME --project-root work/game --config work/game/options/project.json
```

也可单独初始化已存在工程：

```sh
python scripts/project_vcs.py init --project-root work/game --enabled --backend auto
```

auto 先复用工程已有 Git／SVN；新工程优先 Git，其次在 svn 和 svnadmin 都可用时建立本地 SVN。上级 Git 已管理该路径时复用；整个工程目录被上级 Git 忽略时，为工程建立自己的仓库。明确选择的后端与已有仓库冲突时停止，不迁移或覆盖历史。无法读取已有仓库元数据时也不猜测重建。

SVN 默认在工程旁建立“工程名.svn-repository”，以 file:// URL 建立工作副本；可用 --svn-repository 指定独立位置，不能放在工作副本内。只重用属于该工程的本地仓库，不把任意同名目录当作目标。环境不支持时明确 unavailable／active=false；不创建假仓库，先处理环境缺口或由用户调整选择，不能在未留存版本时假装受控更新。

## 更新文件前后建立提交

启用后，工程内任何工作文件更新都使用 Git／SVN 留存版本，不生成 .bak、backup 目录、带时间戳的旧文件副本或例行源码 ZIP。原始游戏输入继续按来源契约保持只读。原子写入需要的临时文件和事务暂存完成后清理，不作为版本历史。

第一次修改已有文件前，先将本次明确要改的文件纳入版本库并提交基线；完成修改和相应检查后再次提交。可以使用：

```sh
python scripts/project_vcs.py checkpoint --project-root work/game --path tools/adapter.py --path text-manifest.json --message "Before text import"
python scripts/project_vcs.py checkpoint --project-root work/game --path tools/adapter.py --path text-manifest.json --message "Apply accepted translations and verify OPs"
```

`checkpoint` 仅提交显式列出的文件、删除项及工具的版本管理状态。Git 沿用现有身份和签名设置，保留其他暂存内容。自动 SVN 提交仅用于本地 `file://` 仓库，远程提交和推送须单独授权。

初始化后查看 `checkpoint_required`，在修改前完成基线提交。命令失败时保留文件和历史，先解决失败原因。

## 工具联动

enable_project_vcs 由项目运行索引向各模块传递，共享技能沿用选择。文本主清单回导在该开关启用时不创建旧文件副本；项目状态标记还会让旧 CLI／atomic_json 调用遵守该项目的无备份策略。补译导入原本就不生成 .bak。自定义构建器、补丁器和适配器同样遵守项目策略，在更新前后调用版本库留存步骤。

发行验收使用提交号／修订号和文件哈希追溯版本。恢复测试从受控版本和不可变原始输入恢复；不要把复制旧目录当成启用版本管理后的例行流程。未启用该开关的旧接口保持原恢复语义，不自动初始化仓库或替用户选择后端。
