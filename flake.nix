# SPDX-License-Identifier: MIT
{
  description = "micro-itx-nas-4 — Parametric 3D-printable Mini-ITX 4-bay hot-swap NAS enclosure";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.11";

  outputs = { self, nixpkgs }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" "aarch64-darwin" ];
      forAllSystems = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});

      # Shared libraries the CadQuery/OCP wheels load at runtime on Linux.
      ocpEnv = pkgs: pkgs.lib.optionalString pkgs.stdenv.hostPlatform.isLinux ''
        export LD_LIBRARY_PATH="${pkgs.lib.makeLibraryPath (with pkgs; [
          stdenv.cc.cc.lib libglvnd mesa fontconfig freetype zlib expat
          libx11 libxext libxrender libxi libxmu libxt
        ])}''${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
      '';
    in
    {
      devShells = forAllSystems (pkgs: {
        default = pkgs.mkShell {
          packages = [ pkgs.python312 ];
          shellHook = ocpEnv pkgs;
        };
      });

      packages = forAllSystems (pkgs: {
        stencils = pkgs.runCommand "micro-itx-nas-4-stencils" { nativeBuildInputs = [ pkgs.python312 ]; } ''
          python3 ${self}/scripts/generate_stencils.py --out "$out/dust-filter-stencils-letter-1to1.pdf"
        '';
      });

      apps = forAllSystems (pkgs:
        let
          app = name: description: commands: {
            type = "app";
            meta.description = description;
            program = toString (pkgs.writeShellScript "micro-itx-nas-4-${name}" ''
              set -euo pipefail
              export PATH="${pkgs.python312}/bin:$PATH"
              ${ocpEnv pkgs}
              ${commands}
            '');
          };
          cq = script: ''./scripts/run_cq.sh scripts/generate_${script}.py "$@"'';
          stencils = ''python3 scripts/generate_stencils.py "$@"'';
        in
        {
          setup = app "setup" "Create the local CadQuery virtualenv" "./scripts/run_cq.sh --setup";
          "3mf" = app "3mf" "Generate all print-ready 3MF files and run the B-Rep audit" (cq "3mf");
          step = app "step" "Generate STEP parts and assemblies" (cq "step");
          viewer = app "viewer" "Generate the offline interactive 3D viewer" (cq "viewer");
          stencils = app "stencils" "Generate the 1:1 dust-filter stencil PDF" stencils;
          all = app "all" "Regenerate all outputs" (nixpkgs.lib.concatLines [ (cq "3mf") (cq "step") (cq "viewer") stencils ]);
        });

      checks = forAllSystems (pkgs: {
        # Fails when params.toml or the generator changes without regenerating the committed PDF.
        stencils-current = pkgs.runCommand "check-stencils-current" { } ''
          cmp ${self.packages.${pkgs.stdenv.hostPlatform.system}.stencils}/dust-filter-stencils-letter-1to1.pdf \
            ${self}/output/stencils/dust-filter-stencils-letter-1to1.pdf
          touch "$out"
        '';
      });
    };
}
