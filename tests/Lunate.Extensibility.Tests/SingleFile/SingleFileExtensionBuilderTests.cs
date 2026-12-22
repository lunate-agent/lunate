using Lunate.Extensibility;

namespace Lunate.Extensibility.Tests;

public sealed class SingleFileExtensionBuilderTests
{
    [Fact]
    public void The_builder_reports_the_toolset_it_was_given()
    {
        using var temp = new TempDirectory();
        SingleFileTarget target = SingleFileTarget.Of(new Version(11, 0, 0), "test-rid");

        var builder = new SingleFileExtensionBuilder(
            new ExtensionHostOptions { StorePath = temp.Root },
            target: target
        );

        Assert.Equal(target, builder.Target);
    }

    [Fact]
    public void The_builder_defaults_to_the_current_toolset()
    {
        using var temp = new TempDirectory();

        var builder = new SingleFileExtensionBuilder(
            new ExtensionHostOptions { StorePath = temp.Root }
        );

        Assert.Equal(SingleFileTarget.Current(), builder.Target);
    }
}
