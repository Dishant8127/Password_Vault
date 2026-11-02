import { Navbar } from './components/ui/Navbar';
import { Footer } from './components/ui/Footer';
import { HeroSection } from './sections/HeroSection';
import { ProductSection } from './sections/ProductSection';
import { FeaturesSection } from './sections/FeaturesSection';
import { SecuritySection } from './sections/SecuritySection';
import { PricingSection } from './sections/PricingSection';
import { DownloadSection } from './sections/DownloadSection';
import { FAQSection } from './sections/FAQSection';

function App() {
  return (
    <>
      <Navbar />
      <main>
        <HeroSection />
        <ProductSection />
        <FeaturesSection />
        <SecuritySection />
        <PricingSection />
        <FAQSection />
        <DownloadSection />
      </main>
      <Footer />
    </>
  );
}

export default App;
