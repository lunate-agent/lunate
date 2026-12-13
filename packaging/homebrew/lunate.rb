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
    url "https://github.com/lunate-agent/lunate/releases/download/v0.10.0/lunate-osx-arm64.tar.gz"
    sha256 "cb4cbc4fe7c4bff4356106b20f47267a2a97c5eb38830bec559a9c0f0a5d6151"
  elsif OS.linux?
    url "https://github.com/lunate-agent/lunate/releases/download/v0.10.0/lunate-linux-x64.tar.gz"
    sha256 "62879601a79a671b0f494d20e09bc872d4f0883bee5b30b6c7516e9cafe38f66"
  end

  def install
    bin.install "lunate"
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/lunate --version")
  end
end
