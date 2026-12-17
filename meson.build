project('gi-sphinx-gen', version: '0.1.0', meson_version: '>= 0.59.0')

gi_sphinx_gen = files('gi-sphinx-gen')

# Makes find_program('gi-sphinx-gen') resolve to this script in the parent project
meson.override_find_program('gi-sphinx-gen', gi_sphinx_gen[0])

gi_sphinx_gen_dep = declare_dependency(
  variables: {'program': meson.current_source_dir() / 'gi-sphinx-gen'})
meson.override_dependency('gi-sphinx-gen', gi_sphinx_gen_dep)

if not meson.is_subproject()
  install_data('gi-sphinx-gen', install_dir: get_option('bindir'),
               install_mode: 'rwxr-xr-x')
  install_subdir('gi_sphinx_gen', install_dir: get_option('datadir') / 'gi-sphinx-gen',
                 exclude_directories: '__pycache__')
endif
