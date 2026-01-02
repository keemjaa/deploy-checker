"""
JSON出力用レポーター
"""

import json
from dataclasses import asdict
from typing import Any


class JsonReporter:
    """JSON出力用レポーター"""
    
    def __init__(self, pretty: bool = True):
        self.pretty = pretty
    
    def generate(self, report) -> str:
        """レポートをJSON形式で生成"""
        # dataclass を dict に変換
        report_dict = {
            'timestamp': report.timestamp,
            'summary': {
                'total_checks': report.total_checks,
                'passed': report.passed,
                'failed': report.failed,
                'warnings': report.warnings,
                'skipped': report.skipped,
                'errors': report.errors,
            },
            'results': []
        }
        
        for result in report.results:
            result_dict = {
                'category': result.category,
                'resource_name': result.resource_name,
                'check_type': result.check_type,
                'status': result.status.value,
                'message': result.message,
            }
            
            if result.expected is not None:
                result_dict['expected'] = result.expected
            if result.actual is not None:
                result_dict['actual'] = result.actual
            if result.details:
                result_dict['details'] = result.details
            
            report_dict['results'].append(result_dict)
        
        if self.pretty:
            return json.dumps(report_dict, indent=2, ensure_ascii=False)
        else:
            return json.dumps(report_dict, ensure_ascii=False)
    
    def generate_ndjson(self, report) -> str:
        """Newline Delimited JSON形式で生成（ログ解析向け）"""
        lines = []
        
        # サマリー行
        summary = {
            'type': 'summary',
            'timestamp': report.timestamp,
            'total_checks': report.total_checks,
            'passed': report.passed,
            'failed': report.failed,
            'warnings': report.warnings,
            'skipped': report.skipped,
            'errors': report.errors,
        }
        lines.append(json.dumps(summary, ensure_ascii=False))
        
        # 各結果を1行ずつ
        for result in report.results:
            result_dict = {
                'type': 'result',
                'timestamp': report.timestamp,
                'category': result.category,
                'resource_name': result.resource_name,
                'check_type': result.check_type,
                'status': result.status.value,
                'message': result.message,
            }
            if result.expected is not None:
                result_dict['expected'] = result.expected
            if result.actual is not None:
                result_dict['actual'] = result.actual
            
            lines.append(json.dumps(result_dict, ensure_ascii=False))
        
        return "\n".join(lines)
