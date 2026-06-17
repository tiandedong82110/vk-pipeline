# -*- coding: utf-8 -*-
"""vk-pipeline CLI 入口"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from rich.console import Console
from rich.table import Table

from src.config import get_config
from src.pipeline import Pipeline
from src.knowledge.format_exporter import FormatExporter

console = Console()


def _cmd_extract(args):
    pipeline = Pipeline()
    pipeline.extract_videos(args.input)


def _cmd_transcribe(args):
    """转录指定目录下的视频（使用本地 Whisper）"""
    from src.transcribe.transcriber import Transcriber

    config = get_config()
    config.output.ensure()
    transcriber = Transcriber()

    input_path = Path(args.input)
    if input_path.is_file():
        video_files = [input_path] if input_path.suffix.lower() in ('.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv') else []
    elif input_path.is_dir():
        video_files = [f for f in input_path.rglob("*") if f.suffix.lower() in ('.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv')]
    else:
        console.print(f"[red]输入路径不存在: {input_path}[/red]")
        sys.exit(1)

    if not video_files:
        console.print("[yellow]没有找到视频文件[/yellow]")
        sys.exit(0)

    console.print(f"[cyan]找到 {len(video_files)} 个视频文件[/cyan]")

    for vf in video_files:
        console.print(f"\\n[bold]处理: {vf.name}[/bold]")
        try:
            result = transcriber.transcribe(vf, method="whisper", language="zh")
            out_path = config.output.transcript_dir / f"{result.video_id}.json"
            result.save_json(out_path)
            console.print(f"  [green]转录完成: {out_path.name}[/green]")
            console.print(f"  语言: {result.language} | 分段: {len(result.segments)} | 文本长度: {len(result.full_text)}")
        except Exception as e:
            console.print(f"  [red]转录失败: {e}[/red]")


def _cmd_analyze(args):
    pipeline = Pipeline()
    analyses = pipeline.analyze_videos(args.input, batch=args.batch)
    if args.export:
        all_kp = []
        for a in analyses:
            all_kp.extend(a.knowledge_points)
        FormatExporter.export(analyses, all_kp)
        console.print("[bold green]知识导出完成[/bold green]")


def _cmd_run(args):
    video_dir = r"C:/Users/Mr田/Documents/抖音缓存文件位置/阿良说升学_视频"
    pipeline = Pipeline()

    console.print("[bold cyan]启动完整 Pipeline...[/bold cyan]")
    stats = pipeline.run_full_pipeline(
        video_directories=[video_dir],
        skip_transcribe=args.skip_transcribe,
        skip_analyze=args.skip_analyze,
    )

    # 导出知识：从磁盘加载已有的分析结果
    if not args.skip_export:
        output_dir = Path("output")
        output_dir.mkdir(parents=True, exist_ok=True)

        analyses = pipeline._load_existing_analyses_from_disk()
        if analyses:
            from src.models import KnowledgePoint as KP
            # Convert dict knowledge_points to KnowledgePoint objects in-place
            for a in analyses:
                converted = []
                for kp in a.knowledge_points:
                    if isinstance(kp, dict):
                        converted.append(KP(**kp))
                    else:
                        converted.append(kp)
                a.knowledge_points = converted
            knowledge_points = []
            for a in analyses:
                knowledge_points.extend(a.knowledge_points)
            exporter = FormatExporter()
            exporter.export(analyses, knowledge_points)
            console.print("[bold green]已导出知识卡片/训练数据/专家摘要到 output/ 目录[/bold green]")
        else:
            console.print("[yellow]没有分析结果可导出[/yellow]")

    # 打印统计
    table = Table(title="Pipeline 执行统计")
    table.add_column("阶段", style="cyan")
    table.add_column("状态", style="green")
    for stage, status in stats.items():
        table.add_row(stage, str(status))
    console.print(table)


def _cmd_live(args):
    """直播实时分析：streamlink + ffmpeg + live_transcribe + live_analyzer"""
    url = args.url
    output_path = args.output if hasattr(args, 'output') and args.output else "output/live_knowledge.jsonl"
    threshold = args.threshold if hasattr(args, 'threshold') and args.threshold else 500
    quality = args.quality if hasattr(args, 'quality') and args.quality else "best"

    console.print(f"[bold cyan][live] 开始分析直播: {url}[/bold cyan]")
    console.print(f"[dim][live] 质量: {quality} | 分析阈值: {threshold} 字 | 输出: {output_path}[/dim]")

    # 确认 streamlink 已安装
    try:
        subprocess.run(["streamlink", "--version"], capture_output=True, timeout=10)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        console.print("[red][live] streamlink 未安装或未加入 PATH。请运行: pip install streamlink[/red]")
        sys.exit(1)

    # 确认 ffmpeg 已安装
    try:
        subprocess.run(["ffmpeg", "-version"], capture_output=True, timeout=10)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        console.print("[red][live] ffmpeg 未安装或未加入 PATH。请先安装 ffmpeg。[/red]")
        sys.exit(1)

    # 构建管道: streamlink <url> <quality> - | ffmpeg -i pipe: -ar 16000 -ac 1 -f s16le - | python live_transcribe.py | python live_analyzer.py --output <path> --threshold <threshold>
    # 注意：管道需要设置环境变量以支持 UTF-8
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"

    # 获取当前 Python 路径和 vk-pipeline 项目根目录
    python_exe = sys.executable
    script_dir = Path(__file__).parent  # src/
    project_root = script_dir.parent  # vk-pipeline/

    # 脚本路径
    transcribe_script = project_root / "src" / "live" / "live_transcribe.py"
    analyzer_script = project_root / "src" / "live" / "live_analyzer.py"

    if not transcribe_script.exists():
        console.print(f"[red][live] 找不到转录脚本: {transcribe_script}[/red]")
        sys.exit(1)
    if not analyzer_script.exists():
        console.print(f"[red][live] 找不到分析脚本: {analyzer_script}[/red]")
        sys.exit(1)

    console.print(f"[dim][live] 管道: streamlink -> ffmpeg -> live_transcribe.py -> live_analyzer.py[/dim]")
    console.print(f"[dim][live] 按 Ctrl+C 停止直播分析[/dim]\\n")

    try:
        # 构建管道命令
        # 用 subprocess.Popen 链式管道
        processes = []

        # 1. streamlink 拉流，输出到 stdout
        streamlink_proc = subprocess.Popen(
            ["streamlink", url, quality, "--stdout"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )

        # 2. ffmpeg 转码为 16kHz mono PCM
        ffmpeg_proc = subprocess.Popen(
            [
                "ffmpeg", "-loglevel", "warning",
                "-i", "pipe:0",
                "-ar", "16000",
                "-ac", "1",
                "-f", "s16le",
                "-",
            ],
            stdin=streamlink_proc.stdout,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        # 关闭 streamlink 的 stdout 副本（ffmpeg 已经接管）
        streamlink_proc.stdout.close()

        # 3. live_transcribe.py 读取 PCM，输出 JSONL
        transcribe_proc = subprocess.Popen(
            [python_exe, str(transcribe_script)],
            stdin=ffmpeg_proc.stdout,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        ffmpeg_proc.stdout.close()

        # 4. live_analyzer.py 读取 JSONL，输出知识
        analyzer_proc = subprocess.Popen(
            [python_exe, str(analyzer_script), "--output", str(output_path), "--threshold", str(threshold)],
            stdin=transcribe_proc.stdout,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        transcribe_proc.stdout.close()

        # 读取 live_analyzer 的 stdout（知识输出）并打印
        print("[bold green][live] 直播分析已启动，输出知识要点...[/bold green]\\n")
        try:
            for line in analyzer_proc.stdout:
                sys.stdout.buffer.write(line)
                sys.stdout.buffer.write(b"\\n")
                sys.stdout.buffer.flush()
        except BrokenPipeError:
            pass

        # 等待所有进程结束
        analyzer_proc.wait()
        transcribe_proc.wait()
        ffmpeg_proc.wait()
        streamlink_proc.wait()

        # 检查是否有错误
        for name, proc in [("streamlink", streamlink_proc), ("ffmpeg", ffmpeg_proc),
                           ("transcribe", transcribe_proc), ("analyzer", analyzer_proc)]:
            rc = proc.returncode
            stderr_output = proc.stderr.read().decode("utf-8", errors="replace").strip()
            if stderr_output and rc != 0:
                console.print(f"[red][live] {name} 退出码 {rc}: {stderr_output[:500]}[/red]")

        if analyzer_proc.returncode == 0:
            console.print(f"\\n[bold green][live] 分析完成! 知识已保存到: {output_path}[/bold green]")
        else:
            console.print(f"\\n[yellow][live] 分析非正常结束 (退出码: {analyzer_proc.returncode})[/yellow]")

    except KeyboardInterrupt:
        console.print("\\n[yellow][live] 用户中断，正在停止...[/yellow]")
    except FileNotFoundError as e:
        console.print(f"[red][live] 命令未找到: {e}[/red]")
    except Exception as e:
        console.print(f"[red][live] 管道启动失败: {e}[/red]")
    finally:
        # 清理残留进程
        for proc in [streamlink_proc, ffmpeg_proc, transcribe_proc, analyzer_proc]:
            try:
                if proc.poll() is None:
                    proc.terminate()
            except Exception:
                pass


def main():
    parser = argparse.ArgumentParser(description="vk-pipeline - 抖音视频知识提取工具")
    subparsers = parser.add_subparsers(dest="command", help="子命令")

    extract_parser = subparsers.add_parser("extract", help="提取视频")
    extract_parser.add_argument("--input", required=True, help="输入视频文件或目录")

    transcribe_parser = subparsers.add_parser("transcribe", help="语音转录")
    transcribe_parser.add_argument("--input", required=True, help="输入视频文件或目录")

    analyze_parser = subparsers.add_parser("analyze", help="分析视频")
    analyze_parser.add_argument("--input", required=True, help="输入视频文件或目录")
    analyze_parser.add_argument("--batch", action="store_true", help="批量模式")
    analyze_parser.add_argument("--export", action="store_true", help="分析后导出知识")

    run_parser = subparsers.add_parser("run", help="运行完整 pipeline")
    run_parser.add_argument("--input", required=True, help="输入视频文件或目录")
    run_parser.add_argument("--skip-transcribe", action="store_true", help="跳过转录")
    run_parser.add_argument("--skip-analyze", action="store_true", help="跳过分析")
    run_parser.add_argument("--skip-export", action="store_true", help="跳过知识导出")

    # live 子命令
    live_parser = subparsers.add_parser("live", help="直播实时分析")
    live_parser.add_argument("--url", required=True, help="直播流地址 (如 B站/抖音直播间 URL)")
    live_parser.add_argument("--output", default="output/live_knowledge.jsonl", help="知识输出文件路径")
    live_parser.add_argument("--threshold", type=int, default=500, help="累积字数阈值（默认 500）")
    live_parser.add_argument("--quality", default="best", help="直播流质量 (默认 best)")

    args = parser.parse_args()

    if args.command == "extract":
        _cmd_extract(args)
    elif args.command == "transcribe":
        _cmd_transcribe(args)
    elif args.command == "analyze":
        _cmd_analyze(args)
    elif args.command == "run":
        _cmd_run(args)
    elif args.command == "live":
        _cmd_live(args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
