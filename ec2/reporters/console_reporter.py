"""
コンソール出力用レポーター
"""

from typing import List
from dataclasses import asdict


class ConsoleReporter:
    """コンソール出力用レポーター"""
    
    # ANSIカラーコード
    COLORS = {
        'PASS': '\033[92m',   # 緑
        'FAIL': '\033[91m',   # 赤
        'WARN': '\033[93m',   # 黄
        'SKIP': '\033[90m',   # グレー
        'ERROR': '\033[95m',  # マゼンタ
        'RESET': '\033[0m',
        'BOLD': '\033[1m',
    }
    
    def __init__(self, use_colors: bool = True):
        self.use_colors = use_colors
    
    def _colorize(self, text: str, color: str) -> str:
        """テキストに色を付ける"""
        if not self.use_colors:
            return text
        color_code = self.COLORS.get(color, '')
        reset = self.COLORS['RESET']
        return f"{color_code}{text}{reset}"
    
    def _status_icon(self, status: str) -> str:
        """ステータスに対応するアイコン"""
        icons = {
            'PASS': '✓',
            'FAIL': '✗',
            'WARN': '⚠',
            'SKIP': '○',
            'ERROR': '⊘',
        }
        return icons.get(status, '?')
    
    def generate(self, report) -> str:
        """レポートを生成"""
        lines = []
        
        # ヘッダー
        lines.append("")
        lines.append(self._colorize("=" * 70, 'BOLD'))
        lines.append(self._colorize("  AWS デプロイチェックレポート", 'BOLD'))
        lines.append(self._colorize("=" * 70, 'BOLD'))
        lines.append(f"  実行日時: {report.timestamp}")
        lines.append("")
        
        # サマリー
        lines.append(self._colorize("-" * 70, 'BOLD'))
        lines.append("  サマリー")
        lines.append(self._colorize("-" * 70, 'BOLD'))
        
        summary_parts = []
        if report.passed > 0:
            summary_parts.append(self._colorize(f"PASS: {report.passed}", 'PASS'))
        if report.failed > 0:
            summary_parts.append(self._colorize(f"FAIL: {report.failed}", 'FAIL'))
        if report.warnings > 0:
            summary_parts.append(self._colorize(f"WARN: {report.warnings}", 'WARN'))
        if report.skipped > 0:
            summary_parts.append(self._colorize(f"SKIP: {report.skipped}", 'SKIP'))
        if report.errors > 0:
            summary_parts.append(self._colorize(f"ERROR: {report.errors}", 'ERROR'))
        
        lines.append(f"  合計: {report.total_checks} チェック | " + " | ".join(summary_parts))
        lines.append("")
        
        # カテゴリ別に結果をグループ化
        results_by_category = {}
        for result in report.results:
            category = result.category
            if category not in results_by_category:
                results_by_category[category] = []
            results_by_category[category].append(result)
        
        # カテゴリ別の結果を出力
        for category, results in sorted(results_by_category.items()):
            lines.append(self._colorize("-" * 70, 'BOLD'))
            lines.append(f"  {category}")
            lines.append(self._colorize("-" * 70, 'BOLD'))
            
            for result in results:
                status = result.status.value
                icon = self._status_icon(status)
                colored_status = self._colorize(f"[{status}]", status)
                colored_icon = self._colorize(icon, status)
                
                # メイン行
                lines.append(f"  {colored_icon} {colored_status} {result.resource_name}")
                lines.append(f"      └─ {result.check_type}: {result.message}")
                
                # 期待値と実際値がある場合
                if result.expected is not None and result.actual is not None:
                    lines.append(f"         期待: {result.expected}")
                    lines.append(f"         実際: {result.actual}")
                
                # 詳細がある場合（FAILまたはWARNのみ）
                if result.details and status in ['FAIL', 'WARN', 'ERROR']:
                    for key, value in result.details.items():
                        if isinstance(value, (list, dict)):
                            continue  # 複雑な値はスキップ
                        lines.append(f"         {key}: {value}")
            
            lines.append("")
        
        # フッター
        lines.append(self._colorize("=" * 70, 'BOLD'))
        
        # 最終結果
        if report.failed > 0 or report.errors > 0:
            lines.append(self._colorize("  結果: NG - 問題が検出されました", 'FAIL'))
        elif report.warnings > 0:
            lines.append(self._colorize("  結果: OK (警告あり)", 'WARN'))
        else:
            lines.append(self._colorize("  結果: OK - 全てのチェックに合格しました", 'PASS'))
        
        lines.append(self._colorize("=" * 70, 'BOLD'))
        lines.append("")
        
        return "\n".join(lines)
    
    def generate_simple(self, report) -> str:
        """シンプルな形式でレポートを生成（CI/CD向け）"""
        lines = []
        
        for result in report.results:
            status = result.status.value
            line = f"[{status}] {result.category}/{result.resource_name} - {result.check_type}: {result.message}"
            if result.expected and result.actual:
                line += f" (expected: {result.expected}, actual: {result.actual})"
            lines.append(line)
        
        lines.append("")
        lines.append(f"Total: {report.total_checks}, Pass: {report.passed}, Fail: {report.failed}, Warn: {report.warnings}")
        
        return "\n".join(lines)
