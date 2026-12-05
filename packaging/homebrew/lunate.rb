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
    url "https://github.com/lunate-agent/lunate/releases/download/v0.9.0/lunate-osx-arm64.tar.gz"
    sha256 "db2b79ba0d0bcf977719a87d88bea6ade65fffea5929b2c971a29ec456f199f1"
  elsif OS.linux?
    url "https://github.com/lunate-agent/lunate/releases/download/v0.9.0/lunate-linux-x64.tar.gz"
    sha256 "1558a881649be530f7d98f3b80bddbbe2fc78b4d505e3ba6b720383fed5ea9f6"
  end

  def install
    bin.install "lunate"
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/lunate --version")
  end
end
