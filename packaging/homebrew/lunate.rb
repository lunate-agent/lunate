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
    url "https://github.com/lunate-agent/lunate/releases/download/v0.12.0/lunate-osx-arm64.tar.gz"
    sha256 "58665ec1f9ef1acf0bab8950a4dc6ac246426eea8a226ce77925e9800a522dfd"
  elsif OS.linux?
    url "https://github.com/lunate-agent/lunate/releases/download/v0.12.0/lunate-linux-x64.tar.gz"
    sha256 "590ed8a7f5ae117cf497028acc22c0dba3686dc3c07673abe9b2c6ccab284c47"
  end

  def install
    bin.install "lunate"
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/lunate --version")
  end
end
