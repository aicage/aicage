from unittest import TestCase, mock

from aicage.runtime.credential_agent import forwarding, image_setup
from aicage.runtime.credential_agent._resource_models import _CredentialProtocol


class CredentialImageSetupTests(TestCase):
    @staticmethod
    def test_prepare_credential_image_skips_when_credentials_are_disabled() -> None:
        interaction = mock.Mock()
        plan = forwarding._CredentialPlan([], [], [], None, None)

        with mock.patch.object(image_setup, "util_image_setup_action") as plan_mock:
            image_setup.prepare_credential_image(plan, interaction)

        plan_mock.assert_not_called()
        interaction.execute_utility_image_setup.assert_not_called()

    @staticmethod
    def test_prepare_credential_image_skips_a_current_image() -> None:
        interaction = mock.Mock()
        plan = forwarding._CredentialPlan([], [], [_CredentialProtocol.SSH], None, None)

        with mock.patch.object(
            image_setup,
            "util_image_setup_action",
            return_value=image_setup.UtilImageSetupAction.SKIP,
        ):
            image_setup.prepare_credential_image(plan, interaction)

        interaction.execute_utility_image_setup.assert_not_called()

    @staticmethod
    def test_prepare_credential_image_executes_required_setup() -> None:
        interaction = mock.Mock()
        plan = forwarding._CredentialPlan([], [], [_CredentialProtocol.GPG], None, None)
        with (
            mock.patch.object(
                image_setup,
                "util_image_setup_action",
                return_value=image_setup.UtilImageSetupAction.SETUP,
            ),
        ):
            image_setup.prepare_credential_image(plan, interaction)

        interaction.execute_utility_image_setup.assert_called_once_with(
            image_setup.CREDENTIAL_AGENT_IMAGE,
            image_setup.UtilImageSetupAction.SETUP,
        )
