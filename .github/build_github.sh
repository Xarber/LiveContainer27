#!/bin/bash
set -euo pipefail
: "${archive_path:?}" "${scheme:?}"
export PYTHONDONTWRITEBYTECODE=1

# Only accept the packaging tool reviewed for this pipeline.
curl -fsSL --proto '=https' --retry 2 -o dylibify https://github.com/LiveContainer/dylibify/releases/download/1.0/dylibify
echo "6d23f6a2fc4d8442f87caa1161aebe6ecaafd0e8c41ce205da007efb04fc82c7  dylibify" | shasum -a 256 -c -
chmod +x dylibify
command -v ldid >/dev/null || brew install ldid

mkdir tmp
python3 .github/gh_release.py tmp "$@"
unzip -q tmp/SideStore.ipa -d tmp
mv "$archive_path.xcarchive/Products/Applications" Payload
host=Payload/LiveContainer.app
mv "$host/Frameworks/SideStoreSupport.framework" tmp/
zip -qr "$scheme.ipa" Payload -x '*/._*' '*/.DS_Store' '__MACOSX/*'
mv tmp/SideStoreSupport.framework "$host/Frameworks/"
python3 .github/configure_combined.py "$host"

# SideStore
mv ./tmp/Payload/SideStore.app ./Payload/LiveContainer.app/Frameworks/SideStoreApp.framework
./dylibify ./Payload/LiveContainer.app/Frameworks/SideStoreApp.framework/SideStore ./Payload/LiveContainer.app/Frameworks/SideStoreApp.framework/SideStore.dylib
rm ./Payload/LiveContainer.app/Frameworks/SideStoreApp.framework/SideStore
mv ./Payload/LiveContainer.app/Frameworks/SideStoreApp.framework/SideStore.dylib ./Payload/LiveContainer.app/Frameworks/SideStoreApp.framework/SideStore
ldid -S"" ./Payload/LiveContainer.app/Frameworks/SideStoreApp.framework/SideStore
cp ./.github/sidelc/LCAppInfo.plist ./Payload/LiveContainer.app/Frameworks/SideStoreApp.framework/

# copy intents
cp ./Payload/LiveContainer.app/Frameworks/SideStoreApp.framework/Intents.intentdefinition ./Payload/LiveContainer.app/
cp ./Payload/LiveContainer.app/Frameworks/SideStoreApp.framework/ViewApp.intentdefinition ./Payload/LiveContainer.app/
cp -r ./Payload/LiveContainer.app/Frameworks/SideStoreApp.framework/Metadata.appintents ./Payload/LiveContainer.app/Metadata.appintents
sed -i '' 's/9SideStore20RefreshAllAppsIntentV/16SideStoreSupport20RefreshAllAppsIntentV/g' ./Payload/LiveContainer.app/Metadata.appintents/extract.actionsdata
sed -i '' 's/9SideStore26RefreshAllAppsWidgetIntentV/16SideStoreSupport26RefreshAllAppsWidgetIntentV/g' ./Payload/LiveContainer.app/Metadata.appintents/extract.actionsdata

# AltWidgetExtension
mv ./Payload/LiveContainer.app/Frameworks/SideStoreApp.framework/PlugIns/AltWidgetExtension.appex ./Payload/LiveContainer.app/PlugIns/LiveWidgetExtension.appex
/usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier com.kdt.livecontainer.LiveWidget"  ./Payload/LiveContainer.app/PlugIns/LiveWidgetExtension.appex/Info.plist
/usr/libexec/PlistBuddy -c "Set :CFBundleExecutable LiveWidgetExtension"  ./Payload/LiveContainer.app/PlugIns/LiveWidgetExtension.appex/Info.plist
mv ./Payload/LiveContainer.app/PlugIns/LiveWidgetExtension.appex/AltWidgetExtension ./Payload/LiveContainer.app/PlugIns/LiveWidgetExtension.appex/LiveWidgetExtension

# Only the moved widget has a new identifier and needs new entitlements.
ldid -S.github/sidelc/LiveWidgetExtension_adhoc.xml "$host/PlugIns/LiveWidgetExtension.appex/LiveWidgetExtension"
zip -qr "$scheme+SideStore.ipa" Payload -x '*/._*' '*/.DS_Store' '__MACOSX/*'
