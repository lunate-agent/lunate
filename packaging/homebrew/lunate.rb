class Lunate < Formula
  desc "Native C# coding agent for the terminal"
  homepage "https://github.com/lunate-agent/lunate"
  license "MIT"

  on_macos do
    depends_on arch: :arm64
  end

  on_linux do
    depends_on arch: :x86_64
  end

  if OS.mac?
    url "https://github.com/lunate-agent/lunate/releases/download/v0.11.0/lunate-osx-arm64.tar.gz"
    sha256 "6686b366de2d6b5c3089ecd00762f1619086b229954e94be86555e0d39867262"
  elsif OS.linux?
    url "https://github.com/lunate-agent/lunate/releases/download/v0.11.0/lunate-linux-x64.tar.gz"
    sha256 "60934860ff07943ca024f41fc581b919a9aa6634c4a2f12d62bf3ad814b6679b"
  end

  def install
    bin.install "lunate"
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/lunate --version")
  end
end
