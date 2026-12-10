import os
import unittest

from app import build_plugins_metrics
from metrics.FAIRMetricsFactory import FAIRMetricsFactory
from modules.evaluator.metric import Metric
from modules.plugin.loader import PluginLoader
from modules.plugin.plugin import Plugin

ROOT_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
PLUGINS_DIR = os.path.join(ROOT_DIR, "plugins") + os.sep
SCHEMA_DIR = os.path.join(ROOT_DIR, "modules", "plugin") + os.sep

BIODIV_PLUGIN_NAME = "FAIR-Checker demonstration biodiversity plugin"
DEFAULT_PLUGIN_NAME = "FAIR-Checker default plugin"


def load_repo_plugins():
    return PluginLoader(
        plugin_directory=PLUGINS_DIR, plugin_schema_directory=SCHEMA_DIR
    ).load()


class PluginMetricsRegistryTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plugins_metrics, cls.default_metrics = build_plugins_metrics(
            load_repo_plugins()
        )

    def test_a_registry_is_built_for_every_plugin(self):
        self.assertIn(BIODIV_PLUGIN_NAME, self.plugins_metrics)
        self.assertIn(DEFAULT_PLUGIN_NAME, self.plugins_metrics)
        self.assertIs(self.default_metrics, self.plugins_metrics[DEFAULT_PLUGIN_NAME])

    def test_biodiv_recommendations_are_used_for_the_biodiv_registry(self):
        # Regression: METRICS_CUSTOM was built from the last loaded plugin
        # only (variable leak), so the biodiv texts never reached the UI.
        r11 = self.plugins_metrics[BIODIV_PLUGIN_NAME]["Metadata includes license"]
        self.assertIn("BioSample", r11.recommendations["weak"])

        f1b = self.plugins_metrics[BIODIV_PLUGIN_NAME]["Persistent IDs"]
        self.assertIn("BioSample", f1b.recommendations["weak"])

    def test_default_recommendations_are_unchanged(self):
        r11 = self.default_metrics["Metadata includes license"]
        self.assertNotIn("BioSample", r11.recommendations["weak"])

    def test_registries_do_not_share_metric_instances(self):
        biodiv_r11 = self.plugins_metrics[BIODIV_PLUGIN_NAME][
            "Metadata includes license"
        ]
        default_r11 = self.default_metrics["Metadata includes license"]
        self.assertIsNot(biodiv_r11, default_r11)
        self.assertNotEqual(biodiv_r11.recommendations, default_r11.recommendations)

    def test_plugin_recommendations_fall_back_to_the_default_plugin(self):
        # A plugin metric defining only 'weak' must inherit the default
        # plugin's 'strong' text, while keeping its own 'weak' text.
        weak_only = Metric(
            "F2A",
            "Structured metadata",
            "Findability",
            "desc",
            {"weak": "custom weak reco"},
        )
        partial_plugin = Plugin(
            "partial plugin", "partial", "0.0.1", "author", "desc", [weak_only]
        )

        plugins_metrics, default_metrics = build_plugins_metrics(
            load_repo_plugins() + [partial_plugin]
        )

        f2a = plugins_metrics["partial plugin"]["Structured metadata"]
        self.assertEqual(f2a.recommendations["weak"], "custom weak reco")
        self.assertEqual(
            f2a.recommendations["strong"],
            default_metrics["Structured metadata"].recommendations["strong"],
        )

    def test_metrics_keys_are_covered_by_every_registry(self):
        expected_keys = set(FAIRMetricsFactory.get_FC_metrics([]).keys())
        for plugin_name, metrics in self.plugins_metrics.items():
            self.assertEqual(set(metrics.keys()), expected_keys, plugin_name)


if __name__ == "__main__":
    unittest.main()