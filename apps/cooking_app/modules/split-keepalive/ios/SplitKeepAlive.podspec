Pod::Spec.new do |s|
  s.name           = 'SplitKeepAlive'
  s.version        = '0.1.0'
  s.summary        = 'S15P31E109-795: short background time for the original-video upload'
  s.description    = 'Asks iOS for the short background time it allows (beginBackgroundTask) while the original video is being sent.'
  s.license        = 'UNLICENSED'
  s.author         = 'robotable'
  s.homepage       = 'https://lab.ssafy.com/s15-final/S15P31E109'
  s.platforms      = { :ios => '16.4' }
  s.swift_version  = '5.9'
  s.source         = { git: '' }
  s.static_framework = true

  s.dependency 'ExpoModulesCore'

  s.source_files = "**/*.{h,m,swift}"
  s.pod_target_xcconfig = {
    'DEFINES_MODULE' => 'YES',
    'SWIFT_COMPILATION_MODE' => 'wholemodule'
  }
end
