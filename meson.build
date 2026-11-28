# NOTE: Meson is used exclusively for Linux builds.
# Windows builds use MSBuild / Visual Studio (build-win/ass.sln).
# macOS builds use native Xcode project (build-mac/ass.xcodeproj).
project(
  'ass',
  ['c', 'cpp'],
  version: run_command('scripts/get_version.sh', check: true).stdout().strip(),
  default_options: ['c_std=gnu11', 'cpp_std=c++17', 'warning_level=2'],
)

if host_machine.system() != 'linux'
  error('Meson build is supported exclusively on Linux. For macOS, use native Xcode (build-mac/ass.xcodeproj). For Windows, use MSBuild (build-win/ass.sln).')
endif


cc = meson.get_compiler('c')
sdl3_dep = dependency('sdl3', required: true)

project_inc = include_directories('app_metadata')

dev_args = []
if get_option('debug')
  dev_args += ['-DASS_DEV_BUILD=1']
endif

executable(
  'ass',
  [
    'src/app/main.c',
  ],
  include_directories: project_inc,
  c_args: ['-D_GNU_SOURCE'] + dev_args,
  dependencies: [sdl3_dep],
)
