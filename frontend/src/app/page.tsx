import Navbar from "@/components/layout/Navbar";
import Footer from "@/components/layout/Footer";
import Hero from "@/components/home/Hero";
import ProcessStrip from "@/components/home/ProcessStrip";
import ProcessSection from "@/components/home/ProcessSection";
import FeaturesSection from "@/components/home/FeaturesSection";
import CallToAction from "@/components/home/CallToAction";

export default function Home() {
  return (
    <>
      <Navbar />
      <main>
        <Hero />
        <ProcessStrip />
        <ProcessSection />
        <FeaturesSection />
        <CallToAction />
      </main>
      <Footer />
    </>
  );
}
