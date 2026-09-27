# -*- coding: utf-8 -*-
"""六大功能域测试模块"""

from tests.integration.comprehensive_e2e.domains.test_user_interaction import UserInteractionTestSuite
from tests.integration.comprehensive_e2e.domains.test_data_processing import DataProcessingTestSuite
from tests.integration.comprehensive_e2e.domains.test_system_response import SystemResponseTestSuite
from tests.integration.comprehensive_e2e.domains.test_error_handling import ErrorHandlingTestSuite
from tests.integration.comprehensive_e2e.domains.test_boundary_conditions import BoundaryConditionsTestSuite
from tests.integration.comprehensive_e2e.domains.test_output_quality import OutputQualityTestSuite

ALL_DOMAINS = [
    ("user_interaction", UserInteractionTestSuite, "用户交互域"),
    ("data_processing", DataProcessingTestSuite, "数据处理域"),
    ("system_response", SystemResponseTestSuite, "系统响应域"),
    ("error_handling", ErrorHandlingTestSuite, "错误处理域"),
    ("boundary_conditions", BoundaryConditionsTestSuite, "边界条件域"),
    ("output_quality", OutputQualityTestSuite, "输出质量域"),
]
