# SPDX-License-Identifier: GPL-3.0-only
# Build from the checkout with --build-in-place and --define "ui gtk" or "ui qt".
%{!?ui:%global ui gtk}
%global debug_package %{nil}

Name:           orbit-link-%{ui}
Version:        %(python3 -B -c 'from orbit import __version__; print(__version__)')
Release:        1%{?dist}
License:        GPL-3.0-only
URL:            https://github.com/the-cave-dweller/orbit
BuildRequires:  python3
Requires:       python3 >= 3.10
Requires:       python3-gobject%{?_isa}
Requires:       hicolor-icon-theme
# Fedora ships the D-Bus service separately from the Plasma applications.
Requires:       kdeconnectd%{?_isa} >= 24.12
Provides:       orbit-link = %{version}-%{release}

%if "%{ui}" == "gtk"
Summary:        Device sharing and remote control with Orbit and libadwaita
Requires:       gtk4%{?_isa} >= 4.12
Requires:       libadwaita%{?_isa} >= 1.5
Requires:       adwaita-icon-theme
Requires:       librsvg2%{?_isa}
Requires:       glycin-loaders%{?_isa}
Conflicts:      orbit-link-qt
%elif "%{ui}" == "qt"
Summary:        Device sharing and remote control with Orbit and Qt Quick
Requires:       python3-pyside6%{?_isa} >= 6.8
Requires:       qt6-qtbase-gui%{?_isa} >= 6.8
Requires:       qt6-qtdeclarative%{?_isa} >= 6.8
Requires:       qt6-qtsvg%{?_isa} >= 6.8
Conflicts:      orbit-link-gtk
%else
%{error:Choose gtk or qt with --define "ui ..."}
%endif

%description
Orbit uses the KDE Connect service to pair nearby devices, send files,
control playback and use a remote touchpad and keyboard.

%install
ORBIT_UI=%{ui} PREFIX=%{_prefix} DESTDIR="%{buildroot}" bash ./instalar.sh

%files
%license LICENSE
%{_bindir}/orbit-link
%{_datadir}/orbit-link/
%{_docdir}/orbit-link/
%{_datadir}/applications/io.github.the_cave_dweller.Orbit.desktop
%{_datadir}/icons/hicolor/scalable/apps/io.github.the_cave_dweller.Orbit.svg
