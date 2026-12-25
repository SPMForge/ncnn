from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS_DIR = REPO_ROOT / ".github" / "workflows"
PUBLISH_CORE_WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "_publish-upstream-release-core.yml"
SYNC_WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "publish-latest-upstream-alpha.yml"
BACKFILL_WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "publish-upstream-release-manually.yml"
VALIDATE_WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "validate-apple-release-pipeline.yml"
PACKAGE_DOC_PATH = REPO_ROOT / "docs" / "how-to-build" / "swiftpm-binary-package.md"
README_PATH = REPO_ROOT / "README.md"


class ReleaseBranchWorkflowTests(unittest.TestCase):
    def test_generated_sdk_runtime_gates_use_the_vulkan_consumer_runner(self) -> None:
        for path, job in [(VALIDATE_WORKFLOW_PATH, "package_contract"), (PUBLISH_CORE_WORKFLOW_PATH, "release")]:
            workflow = path.read_text()
            section = self._job_section(workflow, job).split("\n  summary:")[0]
            self.assertIn("runs-on: macos-latest\n", section)
            self.assertNotIn("runs-on: macos-15-intel", section)
            self.assertIn("Verify Metal runtime capability", section)
            self.assertIn("MTLCopyAllDevices", section)

    def _job_section(self, workflow: str, job_name: str, next_job_name: str | None = None) -> str:
        start_marker = f"  {job_name}:\n"
        start_index = workflow.index(start_marker)
        if next_job_name is None:
            return workflow[start_index:]
        end_marker = f"  {next_job_name}:\n"
        end_index = workflow.index(end_marker, start_index + len(start_marker))
        return workflow[start_index:end_index]

    def test_repo_keeps_only_packaging_specific_workflows(self) -> None:
        workflow_names = sorted(path.name for path in WORKFLOWS_DIR.glob("*.yml"))
        self.assertEqual(
            workflow_names,
            [
                "_publish-upstream-release-core.yml",
                "publish-latest-upstream-alpha.yml",
                "publish-upstream-release-manually.yml",
                "validate-apple-release-pipeline.yml",
            ],
        )

    def test_sync_workflow_delegates_to_shared_publish_core(self) -> None:
        workflow = SYNC_WORKFLOW_PATH.read_text()
        self.assertIn("name: Publish Latest Upstream Alpha", workflow)
        self.assertIn("schedule:", workflow)
        self.assertIn("workflow_dispatch:", workflow)
        self.assertNotIn("push:", workflow)
        self.assertNotIn("pull_request:", workflow)
        self.assertIn("uses: ./.github/workflows/_publish-upstream-release-core.yml", workflow)
        self.assertIn("release_channel: sync", workflow)
        self.assertIn("publish_to_default_branch: false", workflow)
        self.assertNotIn("moltenvk_version", workflow)
        self.assertNotIn("SPMFORGE_MOLTENVK_VERSION", workflow)
        self.assertNotIn("gh release create", workflow)

    def test_backfill_workflow_delegates_to_shared_publish_core(self) -> None:
        workflow = BACKFILL_WORKFLOW_PATH.read_text()
        self.assertIn("name: Publish Upstream Release Manually", workflow)
        self.assertIn("workflow_dispatch:", workflow)
        self.assertNotIn("schedule:", workflow)
        self.assertNotIn("push:", workflow)
        self.assertNotIn("pull_request:", workflow)
        self.assertIn("uses: ./.github/workflows/_publish-upstream-release-core.yml", workflow)
        self.assertIn('upstream_tag: ${{ inputs.upstream_tag }}', workflow)
        self.assertIn('release_channel: ${{ inputs.release_channel }}', workflow)
        self.assertIn("publish_to_default_branch:", workflow)
        self.assertIn("type: boolean", workflow)
        self.assertIn("default: false", workflow)
        self.assertIn(
            "publish_to_default_branch: ${{ inputs.release_channel == 'stable' && inputs.publish_to_default_branch }}",
            workflow,
        )
        self.assertNotIn("moltenvk_version", workflow)
        self.assertNotIn("SPMFORGE_MOLTENVK_VERSION", workflow)
        self.assertNotIn("publish_to_default_branch: ${{ inputs.release_channel == 'stable' }}", workflow)
        self.assertNotIn("gh release create", workflow)

    def test_publish_core_workflow_owns_release_steps(self) -> None:
        workflow = PUBLISH_CORE_WORKFLOW_PATH.read_text()
        self.assertIn("on:", workflow)
        self.assertIn("workflow_call:", workflow)
        self.assertNotIn("push:", workflow)
        self.assertNotIn("pull_request:", workflow)
        self.assertNotIn("schedule:", workflow)
        self.assertIn("release_channel:", workflow)
        self.assertIn("publish_to_default_branch:", workflow)
        self.assertNotIn("moltenvk_version:", workflow)
        self.assertNotIn("SPMFORGE_MOLTENVK_VERSION", workflow)
        self.assertIn("publish_to_default_branch is only supported for stable releases.", workflow)
        self.assertIn("scripts/spm/source_acquisition.py fetch-tags", workflow)
        self.assertIn("scripts/spm/release_state.py", workflow)
        self.assertIn("inspect-release", workflow)
        self.assertIn("select-publication-tag", workflow)
        self.assertIn('--rendered-current-release-json "$RUNNER_TEMP/candidate-current-release.json"', workflow)
        self.assertIn("scripts/spm/source_acquisition.py export-source", workflow)
        self.assertIn("--output Package.swift", workflow)
        self.assertIn('--package-tag "${{ needs.resolve.outputs.build_tag }}"', workflow)
        self.assertIn("git add Package.swift", workflow)
        self.assertIn("git add config/current_release.json", workflow)
        self.assertIn("gh release create", workflow)
        self.assertIn("scripts/upload_release_assets.py", workflow)
        self.assertIn("gh api --method PATCH", workflow)
        self.assertIn("git switch --detach", workflow)
        self.assertNotIn('release_branch="release/${{ steps.publication_plan.outputs.final_package_tag }}"', workflow)
        self.assertNotIn('git ls-remote --exit-code --heads origin "refs/heads/${release_branch}"', workflow)
        self.assertNotIn('git fetch origin "refs/heads/${release_branch}:refs/remotes/origin/${release_branch}"', workflow)
        self.assertNotIn('git show "refs/remotes/origin/${release_branch}:Package.swift"', workflow)
        self.assertNotIn('git show "refs/remotes/origin/${release_branch}:config/current_release.json"', workflow)
        self.assertIn('git tag "${{ steps.publication_plan.outputs.final_package_tag }}" "${commit_sha}"', workflow)
        self.assertIn('git push origin "refs/tags/${{ steps.publication_plan.outputs.final_package_tag }}"', workflow)
        self.assertNotIn('git push origin "HEAD:refs/heads/', workflow)
        self.assertIn("package tag already exists with a different Package.swift", workflow)
        self.assertIn("package tag already exists with a different config/current_release.json", workflow)
        self.assertIn("release_args+=(--prerelease --latest=false)", workflow)
        self.assertIn("-F make_latest=false", workflow)
        self.assertIn(
            "if: ${{ inputs.publish_to_default_branch && inputs.release_channel == 'stable' && steps.release_status.outputs.mode != 'skip' }}",
            workflow,
        )
        self.assertIn('TARGET_BRANCH="${{ github.event.repository.default_branch || \'main\' }}"', workflow)
        self.assertNotIn("DEVELOPER_DIR:", workflow)

    def test_package_doc_describes_main_release_branch_model(self) -> None:
        document = PACKAGE_DOC_PATH.read_text()
        self.assertIn("main` branch", document)
        self.assertIn("independent wrapper repo", document)
        self.assertIn("`X.Y.Z-alpha.N`", document)
        self.assertIn("`alpha` or `stable`", document)
        self.assertIn("do not update the default branch", document)
        self.assertIn("tag-only", document)
        self.assertIn("immutable generated metadata commits", document)
        self.assertIn("not publish `release/<package_tag>` branches", document)
        self.assertIn("repo-local source acquisition contract", document)
        self.assertIn("preflight_apple_platforms.py", document)
        self.assertIn("validate_package_contract.py", document)
        self.assertIn("ccache", document)
        self.assertIn("Runtime contract record", document)
        self.assertIn("model: `strong-link`", document)
        self.assertIn("install name: `@rpath/MoltenVK.framework/MoltenVK`", document)
        self.assertNotIn("synchwithupstream", document)
        self.assertNotIn("local-debug convenience", document)

    def test_publish_core_runs_packaging_verification_gates(self) -> None:
        workflow = PUBLISH_CORE_WORKFLOW_PATH.read_text()
        build_job = self._job_section(workflow, "build", "release")
        release_job = self._job_section(workflow, "release")
        self.assertIn("python3 -m unittest discover -s tests -p \"test_*.py\"", workflow)
        self.assertIn("python3 scripts/verify_sop_conformance.py", workflow)
        self.assertIn("scripts/spm/preflight_apple_platforms.py", workflow)
        self.assertIn("scripts/spm/validate_mergeable_xcframework.py", workflow)
        self.assertIn("prepare_moltenvk_dependency.py", build_job)
        self.assertIn("--moltenvk-xcframework", build_job)
        self.assertIn("--moltenvk-include-dir", build_job)
        self.assertIn("headers_include_dir", build_job)
        self.assertIn("--require-strong-dependency @rpath/MoltenVK.framework/MoltenVK", build_job)
        self.assertIn("--forbid-dependency @rpath/libvulkan.dylib", build_job)
        self.assertIn("--forbid-dependency @rpath/libvulkan.1.dylib", build_job)
        self.assertIn("runs-on: macos-latest", build_job)
        self.assertNotIn("runs-on: macos-15-intel", build_job)
        self.assertIn("GITHUB_TOKEN: ${{ github.token }}", build_job)
        self.assertNotIn("HOMEBREW_CACHE", build_job)
        self.assertNotIn("restore-homebrew-download-cache", build_job)
        self.assertIn("path: ${{ github.workspace }}/.ccache", build_job)
        self.assertIn("CCACHE_DIR: ${{ github.workspace }}/.ccache", build_job)
        self.assertIn("id: restore_ccache", build_job)
        self.assertIn("uses: actions/cache/restore@v5", build_job)
        self.assertIn("id: build_xcframework", build_job)
        self.assertIn("id: verify_ccache_payload", build_job)
        self.assertIn("uses: actions/cache/save@v5", build_job)
        self.assertIn("steps.restore_ccache.outcome == 'success'", build_job)
        self.assertIn("steps.build_xcframework.outcome == 'success'", build_job)
        self.assertIn("steps.verify_ccache_payload.outcome == 'success'", build_job)
        self.assertIn("steps.restore_ccache.outputs.cache-hit != 'true'", build_job)
        self.assertIn("steps.restore_ccache.outputs.cache-primary-key", build_job)
        self.assertIn("compiler cache remained empty after build-xcframework", build_job)
        self.assertIn("resolve-xcode-version", build_job)
        self.assertIn("preflight-apple-platforms", build_job)
        self.assertIn("ccache-v3", build_job)
        self.assertIn("steps.xcode.outputs.version_key", build_job)
        self.assertIn("hashFiles(", build_job)
        self.assertIn("scripts/spm/build_apple_xcframework.py", build_job)
        self.assertIn("scripts/spm/archive_builder.py", build_job)
        self.assertIn("scripts/spm/packaging.py", build_job)
        self.assertIn("scripts/spm/prepare_moltenvk_dependency.py", build_job)
        self.assertIn("config/moltenvk_dependency.json", build_job)
        self.assertIn("config/platforms.json", build_job)
        self.assertIn("toolchains/ios.toolchain.cmake", build_job)
        self.assertIn("${{ runner.temp }}/spm-artifacts/${{ matrix.variant }}/*.xcframework.zip", build_job)
        self.assertIn(
            "${{ runner.temp }}/spm-artifacts/${{ matrix.variant }}/${{ matrix.variant }}.release.json",
            build_job,
        )
        self.assertIn("fail-fast: false", build_job)
        self.assertIn("retry-upload-artifacts", build_job)
        self.assertIn("retry-download-cpu-artifacts", release_job)
        self.assertIn("retry-download-vulkan-artifacts", release_job)
        self.assertIn("overwrite: true", build_job)
        self.assertIn("build-ccache-stats", build_job)
        self.assertIn("--release-archive artifacts/ncnn/ncnn-*.xcframework.zip", workflow)
        self.assertIn("--release-archive artifacts/ncnn_vulkan/ncnn-*.xcframework.zip", workflow)
        self.assertIn("GITHUB_STEP_SUMMARY", release_job)
        self.assertIn("::notice title=Release decision::", release_job)
        self.assertIn("### Release decision", release_job)
        self.assertIn("Vulkan runtime contract: NCNNVulkan strong-links @rpath/MoltenVK.framework/MoltenVK", release_job)

    def test_validate_workflow_runs_on_push_and_pull_request(self) -> None:
        workflow = VALIDATE_WORKFLOW_PATH.read_text()
        build_job = self._job_section(workflow, "build", "package_contract")
        package_contract_job = self._job_section(workflow, "package_contract")
        self.assertIn("name: Validate Apple Release Pipeline", workflow)
        self.assertIn("push:", workflow)
        self.assertIn("- main", workflow)
        self.assertIn("pull_request:", workflow)
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("upstream_tag:", workflow)
        self.assertIn("moltenvk_version:", workflow)
        self.assertIn("SPMFORGE_MOLTENVK_VERSION: ${{ inputs.moltenvk_version }}", workflow)
        self.assertIn("python3 -m unittest discover -s tests -p \"test_*.py\"", workflow)
        self.assertIn("python3 scripts/verify_sop_conformance.py", workflow)
        self.assertIn("scripts/spm/preflight_apple_platforms.py", workflow)
        self.assertIn("scripts/spm/validate_package_contract.py", workflow)
        self.assertIn("scripts/spm/validate_mergeable_xcframework.py", workflow)
        self.assertIn("prepare_moltenvk_dependency.py", build_job)
        self.assertIn('moltenvk_args+=(--version "$SPMFORGE_MOLTENVK_VERSION")', build_job)
        self.assertIn("--moltenvk-xcframework", build_job)
        self.assertIn("--moltenvk-include-dir", build_job)
        self.assertIn("headers_include_dir", build_job)
        self.assertIn("--require-strong-dependency @rpath/MoltenVK.framework/MoltenVK", build_job)
        self.assertIn("--forbid-dependency @rpath/libvulkan.dylib", build_job)
        self.assertIn("--forbid-dependency @rpath/libvulkan.1.dylib", build_job)
        self.assertIn("scripts/spm/source_acquisition.py fetch-tags", workflow)
        self.assertIn("--explicit-tag \"${{ inputs.upstream_tag }}\"", workflow)
        self.assertIn("package_tag: ${{ steps.resolve.outputs.package_tag }}", workflow)
        self.assertIn('--package-tag "${{ needs.resolve.outputs.package_tag }}"', workflow)
        self.assertIn("runs-on: macos-latest", build_job)
        self.assertNotIn("runs-on: macos-15-intel", build_job)
        self.assertIn("GITHUB_TOKEN: ${{ github.token }}", build_job)
        self.assertNotIn("HOMEBREW_CACHE", build_job)
        self.assertNotIn("restore-homebrew-download-cache", build_job)
        self.assertIn("path: ${{ github.workspace }}/.ccache", build_job)
        self.assertIn("CCACHE_DIR: ${{ github.workspace }}/.ccache", build_job)
        self.assertIn("id: restore_ccache", build_job)
        self.assertIn("uses: actions/cache/restore@v5", build_job)
        self.assertIn("id: build_xcframework", build_job)
        self.assertIn("id: verify_ccache_payload", build_job)
        self.assertIn("uses: actions/cache/save@v5", build_job)
        self.assertIn("steps.restore_ccache.outcome == 'success'", build_job)
        self.assertIn("steps.build_xcframework.outcome == 'success'", build_job)
        self.assertIn("steps.verify_ccache_payload.outcome == 'success'", build_job)
        self.assertIn("steps.restore_ccache.outputs.cache-hit != 'true'", build_job)
        self.assertIn("steps.restore_ccache.outputs.cache-primary-key", build_job)
        self.assertIn("compiler cache remained empty after build-xcframework", build_job)
        self.assertIn("resolve-xcode-version", build_job)
        self.assertIn("preflight-apple-platforms", build_job)
        self.assertIn("ccache-v3", build_job)
        self.assertIn("pinned-moltenvk", build_job)
        self.assertIn("steps.xcode.outputs.version_key", build_job)
        self.assertIn("hashFiles(", build_job)
        self.assertIn("scripts/spm/build_apple_xcframework.py", build_job)
        self.assertIn("scripts/spm/archive_builder.py", build_job)
        self.assertIn("scripts/spm/packaging.py", build_job)
        self.assertIn("scripts/spm/prepare_moltenvk_dependency.py", build_job)
        self.assertIn("config/moltenvk_dependency.json", build_job)
        self.assertIn("config/platforms.json", build_job)
        self.assertIn("toolchains/ios.toolchain.cmake", build_job)
        self.assertIn("${{ runner.temp }}/spm-artifacts/${{ matrix.variant }}/*.xcframework.zip", build_job)
        self.assertIn(
            "${{ runner.temp }}/spm-artifacts/${{ matrix.variant }}/${{ matrix.variant }}.release.json",
            build_job,
        )
        self.assertIn("fail-fast: false", build_job)
        self.assertIn("actions/upload-artifact@v7", build_job)
        self.assertIn("retry-upload-validation-artifacts", build_job)
        self.assertIn("overwrite: true", build_job)
        self.assertIn("build-ccache-stats", build_job)
        self.assertIn("Validate generated package contract", package_contract_job)
        self.assertIn("SPMFORGE_MOLTENVK_VERSION: ${{ inputs.moltenvk_version }}", package_contract_job)
        self.assertIn("actions/download-artifact@v8", package_contract_job)
        self.assertIn("retry-download-cpu-artifacts", package_contract_job)
        self.assertIn("retry-download-vulkan-artifacts", package_contract_job)
        self.assertIn("validate-generated-package-contract", package_contract_job)
        self.assertIn("--release-archive artifacts/ncnn/ncnn-*.xcframework.zip", package_contract_job)
        self.assertIn("--release-archive artifacts/ncnn_vulkan/ncnn-*.xcframework.zip", package_contract_job)
        self.assertNotIn("DEVELOPER_DIR:", workflow)

    def test_readme_describes_wrapper_repo_only(self) -> None:
        readme = README_PATH.read_text()
        self.assertIn("wrapper repository", readme)
        self.assertIn("GitHub Release", readme)
        self.assertIn("Tencent/ncnn", readme)
        self.assertIn("Alpha package tags point directly at immutable generated metadata commits", readme)
        self.assertNotIn("Alpha releases publish from `release/", readme)
        self.assertIn("Stable promotions may update the default branch", readme)
        self.assertNotIn("build for android", readme.lower())
        self.assertNotIn("qq", readme.lower())


if __name__ == "__main__":
    unittest.main()
