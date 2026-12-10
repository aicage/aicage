from unittest import TestCase, mock

from aicage.registry import operation_services
from aicage.registry._image_pull import ImagePullOperation
from aicage.registry._signature import SignatureVerificationOperation
from aicage.registry.ensure_util_image import _UtilityImageOperation


class OperationServicesTests(TestCase):
    def test_create_signature_verification_operation(self) -> None:
        resolved = operation_services.create_signature_verification_operation(
            mock.Mock()
        )

        self.assertIsInstance(resolved, SignatureVerificationOperation)

    def test_create_utility_image_operation(self) -> None:
        resolved = operation_services.create_utility_image_operation(mock.Mock())

        self.assertIsInstance(resolved, _UtilityImageOperation)

    def test_create_image_pull_operation(self) -> None:
        resolved = operation_services.create_image_pull_operation(mock.Mock())

        self.assertIsInstance(resolved, ImagePullOperation)
