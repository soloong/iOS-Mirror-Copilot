# Third-party software

The MIT license covers this project's original sources. The build fetches these separate components from upstream and verifies the pinned digests in build.sh.

- [Appium WebDriverAgent 17.8.0](https://www.npmjs.com/package/appium-webdriveragent/v/17.8.0). The npm archive includes the upstream BSD license and individual source notices. The build retains the archive and places its LICENSE at Contents/Resources/WDA-LICENSE. Local preparation changes the runner bundle identifier for signing.
- [CPython 3.12.15 from python-build-standalone](https://github.com/astral-sh/python-build-standalone/releases/tag/20261021). See the included Python license and notices under Contents/Resources/python. Additional bundled libraries retain their own licenses.
- AppKit, Vision, Xcode and Instruments are Apple technologies. Apple software and accounts are supplied by the user.

This independent project is not affiliated with Apple or Appium.
